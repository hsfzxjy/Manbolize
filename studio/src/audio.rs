use crate::workspace::{atomic_write, Result};
use std::{
    fs::File,
    io::{self, Read, Seek, Write},
    path::Path,
};

pub const RATE: u64 = 32_000;

pub struct Wave {
    file: File,
    offset: u64,
    pub frames: u64,
}

impl Wave {
    pub fn open(path: &Path) -> io::Result<Self> {
        let mut file = File::open(path)?;
        let mut header = [0u8; 80];
        file.read_exact(&mut header[..44])?;
        let rf64 = &header[..4] == b"RF64";
        if rf64 {
            file.read_exact(&mut header[44..])?;
        }
        let at = if rf64 { 48 } else { 12 };
        let format = &header[at..at + 28];
        let bytes = if rf64 {
            u64::from_le_bytes(header[28..36].try_into().unwrap())
        } else {
            u32::from_le_bytes(header[40..44].try_into().unwrap()).into()
        };
        let offset = (at + 32) as u64;
        if (!rf64 && &header[..4] != b"RIFF")
            || &header[8..12] != b"WAVE"
            || (rf64 && &header[12..16] != b"ds64")
            || format != b"fmt \x10\0\0\0\x01\0\x01\0\x00\x7d\0\0\x00\xfa\0\0\x02\0\x10\0data"
            || bytes == 0
            || bytes % 2 != 0
            || file.metadata()?.len().checked_sub(offset) != Some(bytes)
        {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "Invalid Manbolize WAV",
            ));
        }
        Ok(Self {
            file,
            offset,
            frames: bytes / 2,
        })
    }

    pub fn wav(mut self) -> io::Result<Vec<u8>> {
        const MAX_TAKE_BYTES: u64 = 64 * 1024 * 1024;
        let bytes = self.offset + self.frames * 2;
        if bytes > MAX_TAKE_BYTES {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "Take exceeds playback limit",
            ));
        }
        self.file.rewind()?;
        let mut data = Vec::with_capacity(bytes as usize);
        self.file.take(bytes).read_to_end(&mut data)?;
        Ok(data)
    }

    pub fn peaks(mut self) -> io::Result<Vec<[i16; 2]>> {
        let count = self.frames.min(160) as usize;
        let mut peaks = vec![[i16::MAX, i16::MIN]; count];
        let mut buffer = [0u8; 8192];
        self.file.seek(io::SeekFrom::Start(self.offset))?;
        let mut position = 0;
        while position < self.frames {
            let frames = (self.frames - position).min((buffer.len() / 2) as u64);
            self.file.read_exact(&mut buffer[..frames as usize * 2])?;
            for (index, sample) in buffer[..frames as usize * 2].chunks_exact(2).enumerate() {
                let bin = (position + index as u64) * count as u64 / self.frames;
                let pair = &mut peaks[bin as usize];
                let value = i16::from_le_bytes([sample[0], sample[1]]);
                pair[0] = pair[0].min(value);
                pair[1] = pair[1].max(value);
            }
            position += frames;
        }
        Ok(peaks)
    }

    fn copy(mut self, out: &mut impl Write) -> io::Result<()> {
        self.file.seek(io::SeekFrom::Start(self.offset))?;
        let bytes = self.frames * 2;
        if io::copy(&mut self.file.take(bytes), out)? != bytes {
            return Err(io::Error::new(
                io::ErrorKind::UnexpectedEof,
                "Incomplete take",
            ));
        }
        Ok(())
    }
}

pub fn gap_frames(speed: f64) -> u64 {
    let ms = u64::from(unsafe { crate::em_segment_silence_ms() });
    let speed = if (0.75..=1.5).contains(&speed) {
        speed
    } else {
        1.0
    };
    ((RATE * ms) as f64 / (1000.0 * speed)).round() as u64
}

fn header(out: &mut impl Write, bytes: u64) -> io::Result<()> {
    let large = bytes > u64::from(u32::MAX) - 36;
    out.write_all(if large { b"RF64" } else { b"RIFF" })?;
    out.write_all(&(if large { u32::MAX } else { bytes as u32 + 36 }).to_le_bytes())?;
    out.write_all(b"WAVE")?;
    if large {
        out.write_all(b"ds64")?;
        out.write_all(&28u32.to_le_bytes())?;
        out.write_all(&(bytes + 72).to_le_bytes())?;
        out.write_all(&bytes.to_le_bytes())?;
        out.write_all(&(bytes / 2).to_le_bytes())?;
        out.write_all(&0u32.to_le_bytes())?;
    }
    out.write_all(b"fmt \x10\0\0\0\x01\0\x01\0\x00\x7d\0\0\x00\xfa\0\0\x02\0\x10\0data")?;
    out.write_all(&(if large { u32::MAX } else { bytes as u32 }).to_le_bytes())
}

pub fn export(path: &Path, waves: Vec<Wave>, speed: f64) -> Result<()> {
    let gap = gap_frames(speed);
    let count = waves.len() as u64;
    let frames = waves.iter().map(|wave| wave.frames).sum::<u64>() + (count - 1) * gap;
    let silence = vec![0; gap as usize * 2];
    atomic_write(path, |out| {
        header(out, frames * 2)?;
        for (index, wave) in waves.into_iter().enumerate() {
            if index > 0 {
                out.write_all(&silence)?;
            }
            wave.copy(out)?;
        }
        Ok(())
    })
    .map_err(|error| format!("无法导出音频。{error}"))
}
