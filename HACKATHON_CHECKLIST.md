# SwasthyaAI · Sarvam Year-End Hackathon checklist

- **Track** · Hit the Gym
- **Build window** · December 25–29, 2026 IST
- **Submission target** · December 29 at 6 PM IST
- **Deadline** · Midnight at the start of December 30 IST

## Provenance and baseline

- [x] Copy the source files from the pre-existing Macro Tracker at `5b0c07bcdef1aad73984fa4f592f82cf3972f0c3`. This source reference records the starting point for SwasthyaAI.
- [x] Record the existing workflow. FastAPI injects a Gemini provider into the meal parser. Pydantic validates the response, then the route applies signed-in users’ saved portions before rendering the editable HTMX sheet. Saving is a separate action. Existing services compute daily totals, targets and recaps.
- [x] Run the existing suite against an isolated snapshot with fixture data. On December 24 IST, 471 passed. `test_silent_database_fails_fast_with_a_clear_message` stopped at fixture setup because the sandbox denied a localhost TCP bind. No live AI calls were needed.
- [x] Verify the snapshot contains tracked source and assets only. The original Git history, `.env`, local database, virtual environment and caches were excluded. The env example uses blanks or placeholders for credentials.
- [x] The project owner confirmed that the hackathon permits extending an existing project.
- [x] Initialize fresh local Git history for SwasthyaAI.
- [ ] Create the separate public GitHub repository `swasthya-ai` after owner approval.

## Demo journey

- [x] Implement Sarvam 105B meal parsing with Hindi, Hinglish and English prompts, validated estimates, editable review, saved-food overrides and confirmation before saving. Gemini remains selectable. Mocked tests cover the API request, malformed replies, timeouts, missing keys and quota errors. [Sarvam 105B API](https://docs.sarvam.ai/api-reference/chat/chat-completions-v2)
- [x] Verify the live 105B meal flow. On Dec 25 the project owner tested from the local app with a demo account and confirmed the macro estimates saved to the log. The automated coverage uses mocked replies.
- [ ] Saaras transcribes a recorded meal into editable text in the existing composer. Confirm browser audio compatibility, cap recording duration and handle permission, format and upload errors. Send audio only for transcription and use synthetic examples in the demo.
- [ ] The coach answers what to eat next using the signed-in user’s targets, confirmed meal totals, preferences and usual foods. The app computes the remaining targets. Weekly trends are optional if the core demo needs more time.
- [ ] Bulbul speaks the coach’s response on explicit playback. Check Hindi, English and Hinglish, mobile interactions and error states. Track usage without logging secrets or unnecessary user data.
- [ ] Run mocked provider and user-isolation tests. Recheck the database timeout test in an environment with localhost socket access. Verify the full demo with synthetic data and a small number of live Sarvam calls.
- [ ] Assess Today's Workout on Dec 28 after the phone demo is recorded. If there is time, show one workout type with a small, license-checked catalog and a saved routine that reopens without another API call.

## Daily milestones

| Date (IST) | Deliverable | Commit | Leaderboard and submission |
| --- | --- | --- | --- |
| Dec 25 | 105B meal parsing and macro logging verified with a live demo-account test. | `Build SwasthyaAI meal parsing with Sarvam 105B` | Working milestone ready for a leaderboard update once the GitHub repo is public. Post draft below. |
| Dec 26 | Saaras voice-to-meal workflow | Pending | Progress update |
| Dec 27 | Grounded coach and Bulbul playback | Pending | Update with three working products |
| Dec 28 | Mobile polish, integration tests and demo. Assess Today's Workout if the core is stable. | Pending | Second social post draft and reproducible product feedback |
| Dec 29 | README, demo and submission materials by 6 PM IST | Pending | Final leaderboard check and separate Discord submission |

Leaderboard target is 100 points. Progress is scored at the highest stage achieved, up to 25 points. Three integrated products are worth up to 30, five daily commits up to 15, two approved posts up to 20, and product feedback up to 10. Judges account for 90% of the final result. Record actual commits and verified integrations here as they land. The owner handles or approves publication, posts, feedback and submission. [Hackathon scoring and update form](https://www.sarvam.ai/year-end-hackathon)

## Dec 25 verification and post draft

- Mocked test run passed 489 tests, including 18 new cases. One baseline database timeout test requires localhost socket access and was skipped. [Sarvam integration tests](tests/test_sarvam_meal.py)
- For the demo, capture an editable macro preview for a synthetic meal such as `दो रोटी और एक कटोरी दाल`.

> I’m building SwasthyaAI for the Hit the Gym track. I tested the first milestone with a demo account. Sarvam 105B turns an Indian meal description into editable macro estimates, and I can save the meal to my log. Next up is logging meals by voice with Saaras. @SarvamAI @SarvamForDevs #SarvamYearEndHackathon
