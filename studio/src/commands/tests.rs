use super::*;
use std::sync::mpsc;

fn fixture(count: usize) -> (Generation, Uuid, Vec<Uuid>) {
    let id = Uuid::new_v4();
    let segments: Vec<_> = (0..count).map(|_| Uuid::new_v4()).collect();
    let pending = segments.iter().copied().map(Target::for_segment).collect();
    (
        Generation {
            status: Job {
                id: Some(id),
                phase: "running",
                total: count,
                ..Job::default()
            },
            pending,
            ..Generation::default()
        },
        id,
        segments,
    )
}

#[test]
fn first_take_is_alone_then_workers_publish_independently() {
    for contexts in [1, 2, 4] {
        let (job, id, order) = fixture(contexts + 2);
        let job = Mutex::new(job);
        let (starts, started) = mpsc::channel();
        let (releases, released): (Vec<_>, Vec<_>) = order.iter().map(|_| mpsc::channel()).unzip();
        let released: Vec<_> = released.into_iter().map(Mutex::new).collect();
        let (finishes, finished) = mpsc::channel();
        let receive = |rx: &mpsc::Receiver<usize>| {
            rx.recv_timeout(std::time::Duration::from_secs(5)).unwrap()
        };
        thread::scope(|scope| {
            scope.spawn(|| {
                run_segments(
                    contexts,
                    || {
                        let Some((target, _)) = job.lock().unwrap().claim(id) else {
                            return false;
                        };
                        let position = order.iter().position(|&id| id == target.segment).unwrap();
                        starts.send(position).unwrap();
                        receive(&released[position].lock().unwrap());
                        job.lock().unwrap().complete(id, target.segment, || {
                            if position == 1 {
                                Err("independent failure".into())
                            } else {
                                Ok(true)
                            }
                        });
                        finishes.send(position).unwrap();
                        true
                    },
                    || job.lock().unwrap().pending.len(),
                )
            });
            assert_eq!(receive(&started), 0);
            assert_eq!(job.lock().unwrap().snapshot().active, [order[0]]);
            releases[0].send(0).unwrap();
            assert_eq!(receive(&finished), 0);
            let mut active: Vec<_> = (0..contexts).map(|_| receive(&started)).collect();
            active.sort_unstable();
            assert_eq!(active, (1..=contexts).collect::<Vec<_>>());
            assert_eq!(job.lock().unwrap().snapshot().queued, 1);
            // Let the last dispatched task publish and refill its slot while earlier ones wait.
            releases[contexts].send(0).unwrap();
            assert_eq!(receive(&finished), contexts);
            assert_eq!(receive(&started), contexts + 1);
            for release in releases
                .iter()
                .take(contexts)
                .skip(1)
                .chain(releases.last())
            {
                release.send(0).unwrap();
            }
        });
        let job = job.into_inner().unwrap();
        assert!(job.pending.is_empty() && job.active.is_empty());
        assert_eq!(job.status.failed, [order[1]]);
        assert_eq!(job.status.done, order.len() - 1);
    }
}

#[test]
fn cancellation_removes_queued_work_before_active_calls_drain() {
    let (mut job, id, order) = fixture(4);
    let (_, first) = job.claim(id).unwrap();
    let (_, second) = job.claim(id).unwrap();
    job.cancel();
    job.cancel();
    assert_eq!(job.status.phase, "cancelling");
    assert_eq!(job.snapshot().queued, 0);
    assert_eq!(job.snapshot().active, order[..2]);
    assert!(job.claim(id).is_none());
    assert!(first.load(Ordering::Relaxed) && second.load(Ordering::Relaxed));
    for &segment in &order[..2] {
        job.complete(id, segment, || panic!("cancelled task published"));
    }
    assert!(job.active.is_empty());
    let (mut retry, new_id, new_order) = fixture(1);
    retry.claim(new_id).unwrap();
    retry.complete(id, new_order[0], || panic!("late callback published"));
    retry.complete(new_id, new_order[0], || Ok(true));
    retry.cancel();
    assert_eq!(retry.status.done, 1);
    assert_eq!(retry.status.phase, "running");
}

#[test]
fn publication_arbiter_accepts_only_the_winner_and_keeps_other_results() {
    let (mut job, id, order) = fixture(3);
    job.claim(id).unwrap();
    job.claim(id).unwrap();
    job.claim(id).unwrap();
    job.active[0].1.store(true, Ordering::Relaxed);
    job.complete(id, order[0], || {
        panic!("individually cancelled task published")
    });
    let job = Mutex::new(job);
    let (ready, candidate) = mpsc::channel();
    let (resume, paused) = mpsc::channel();
    thread::scope(|scope| {
        let worker_job = &job;
        scope.spawn(move || {
            // The final WAV is ready, but publication waits for the operation lock.
            ready.send(()).unwrap();
            paused.recv().unwrap();
            worker_job
                .lock()
                .unwrap()
                .complete(id, order[2], || panic!("late WAV published"));
        });
        candidate.recv().unwrap();
        let mut job = job.lock().unwrap();
        let second = job.active[0].0;
        job.complete(id, second, || Ok(true));
        job.cancel();
        job.complete(id, second, || panic!("completion repeated"));
        resume.send(()).unwrap();
    });
    let job = job.into_inner().unwrap();
    assert_eq!(job.status.done, 1);
    assert!(job.active.is_empty());
}
