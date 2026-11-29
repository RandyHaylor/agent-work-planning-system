"""Hand labels for the 125 failed content claims, by the index `failures.py content` prints (#0..#124; order is
the order of first appearance in the logs, so it is stable). Labelled by reading each claim and the reviewer's
reason (2026-11-28). Run to get the counts.

real        the reviewer was right: unsupported detail, wrong citation, guessed fact, overstated result, dropped
            or weakened condition that no other item keeps
nitpick     technically unsupported but harmless: the command name or file name is not printed in the cited test
            output, an obvious count (27 - 17 = 10) not printed, branch name not in the commit line
split       nothing-lost false alarm: the item deliberately records one part of a multi-part user answer; the other
            parts are separate items
arguable    could go either way (elaboration of an approved decision, mechanism wording)
uncited_task      a planner instruction to a worker (TASK: ...), no citation at all
uncited_report    a worker turn-in / hand-off / status, no citation at all
uncited_draft     a DRAFT proposal or research note, no citation at all
citation_bug      cites the agent's pre-text ("t.") because of the #78 bug (fixed during the run)
"""
import collections

LABELS = {
    "uncited_task": [9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 37, 77, 79, 98, 106, 115],
    "uncited_draft": [2, 4, 5, 7, 8],
    "uncited_report": [23, 26, 29, 30, 33, 34, 44, 45, 48, 52, 54, 55, 62, 63, 66, 70, 80, 94, 112, 122],
    "citation_bug": [31, 32],
    "split": [0, 39, 60, 73, 75, 76, 78, 95, 97, 102, 105, 114],
    "nitpick": [38, 41, 42, 43, 46, 47, 49, 50, 53, 56, 57, 58, 59, 64, 65, 69, 87, 92, 99, 100, 104, 108, 109,
                111, 117, 118, 119],
    "arguable": [6, 24, 61, 81, 82, 85, 91, 107, 116],
    "real": [1, 3, 25, 27, 28, 35, 36, 40, 51, 67, 68, 71, 72, 74, 83, 84, 86, 88, 89, 90, 93, 96, 101, 103, 110,
             113, 120, 121, 123, 124],
}

if __name__ == "__main__":
    flat = [i for ids in LABELS.values() for i in ids]
    assert sorted(flat) == list(range(125)), "every claim labelled exactly once"
    for label, ids in LABELS.items():
        print(f"{label:15s} {len(ids):3d}")
    print("total", len(flat))
    print(collections.Counter(
        "uncited (by rule)" if k.startswith("uncited") else k for k in LABELS for _ in LABELS[k]))
