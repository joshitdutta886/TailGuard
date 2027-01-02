# TailGuard access-cycle validation

## What to demonstrate

[Play the local 10-second demo](data/results/access-cycle-demo.mp4). Watch the estimated
door state and counts at the bottom, then the alert at 5.13 s. This export uses
the saved door for recording 15. The first frame must show a closed door.
Use the lower door corners where people actually step through.

For a fresh run from the repository, activate the virtual environment and run

```sh
python -m unittest -v
python validate.py 12 17 23 16 21 19
```

The numbers reference local database rows. Replay reads the original uploads and
their own saved coordinates, runs YOLO11n and ByteTrack at the application sampling
rate, and prints state changes, IDs, and alerts. It leaves saved results alone.
For another dataset, substitute its recording IDs. Run `python app.py` for the
browser workflow. New results include a list of openings with playback links.

## Expected and observed outcomes

| Recording and scenario | Expected | Observed | Assessment |
|---|---|---|---|
| 12, one assumed authorized entrant | One entry, no alert | Opening 6.93–10.47 s, one entry, no alert | Passed for count and alert. Authorization cannot be checked. |
| 15, first 10 s of Tailgating.mp4 | Two entries, one high alert | Opening 3.47–7.00 s, two distinct IDs, high alert at 5.13 s | Passed through the full video export and SQLite path on this excerpt. |
| 23, same video with another door marking | Two entries, one high alert | Opening 3.60–7.27 s, one visible entry, medium alert at 5.27 s | Partial. First track disappeared behind the second short of the line. One missed entry. |
| 17, approach without entry | No entry or alert | No opening, no crossing, no alert | Passed. |
| 16, entries in separate cycles | Two entries, no alert | One entry at 9.13 s and one at 33.53 s. No alert. | Passed for counts. First closure estimated late at 17.47 s. Second closure missed before end of clip. |
| 23, later exit sequence | Two exits, no entry alert | Opening 51.67–58.60 s, one exit at 54.20 s, no alert | One missed exit. |
| 21, single exit | One exit, no alert | Opening 3.13–7.07 s, zero tracked exits, no alert | Missed exit. The person first appeared on the floor side. |
| 19, loitering | One medium loitering alert, no access event | Medium at 10.00 s. No opening on rerun. | Initial false opening at 3.67–5.20 s resolved by masking people in the reference frame. |

## Interpretation

All 22 automated tests passed. No false tailgating alerts were observed in these runs. The final reference-mask change was replayed on recording 19. Other recordings were tested before that change.

An access cycle starts and ends on estimated visual state transitions.
The elapsed time between people never defines a cycle. The unit tests include
two entries over seven seconds apart during one opening, two entries less
than a second apart with an intervening close, repeated crossings by one ID,
opposing directions, overlap, and a brief tracker ID change.

The camera measures apparent movement across the marked threshold. A stable
position on each side is evidence of passage. It cannot establish that a person
fully cleared the doorway when their feet are hidden. A medium alert is a review
request. It keeps uncertain people out of the confirmed count.

The samples come from one camera setup and informed the thresholds. Recordings
15 and 23 are identical footage, so they are one sensitivity check. These
results cannot establish accuracy for unseen locations. Lighting, glass,
reflections, changes in camera position and people blocking the door can split
or merge estimated openings. A physical contact would provide stronger evidence.
An access log would be needed to check permission or multiple authorized users.

## Exit alert retest

The earlier results above predate the exit alert rule. Recording 26 used its
own door points. Fresh YOLO tracks for all 899 analyzed frames were replayed
through the application with an isolated database. The [annotated video](data/results/Tailgating-26-entry-exit.mp4)
shows a high entry alert at 5.07 s (two confirmed entries) and a medium exit
alert at 54.73 s (one confirmed exit and one suspected exit). The first person
was initially visible on the floor side at 53.40 s. The last closure was not
confirmed before the clip ended. Recording 21 produced no false alert and its
single exit still lacked a visible crossing. All 25 automated tests passed.
