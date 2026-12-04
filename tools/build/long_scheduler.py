"""Adapt the pinned scheduler's task registry for long-lived local inference."""

from pathlib import Path
import sys

source, target = map(Path, sys.argv[1:])
text = source.read_text(encoding="utf-8")
anchor = "    const TaskId id = impl_->next_id++;"
if text.count(anchor) != 1:
    raise RuntimeError("Unexpected pinned Genie scheduler")
# wait() treats an absent task as finished; cancel() already rejects a ready future.
replacement = """    std::erase_if(impl_->tasks, [](const auto& entry) {
        return entry.second.future.wait_for(std::chrono::seconds(0)) == std::future_status::ready;
    });
"""
target.write_text(text.replace(anchor, replacement + anchor), encoding="utf-8")
