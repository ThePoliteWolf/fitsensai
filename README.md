# FitSensAI

**Your Personal Health Companion.**

**[Open the live FitSensAI app](https://fitsensai.onrender.com/)**

FitSensAI helps you log Indian meals and plan workouts in your own language. You can describe lunch in rotis and katoris without weighing each ingredient, review the calorie and macro estimates, then save them to your daily log. At the gym, say which muscles you want to train and how much time you have. Explore the plan with interactive 3D guides and spoken form cues.

**Works in English and 10 Indian languages:** Hindi, Bengali, Tamil, Telugu, Kannada, Malayalam, Marathi, Gujarati, Punjabi and Odia. [See a real run in all ten](#languages).

[Try as a guest](#try-fitsensai-as-a-guest) · [Sarvam products](#how-fitsensai-uses-sarvam) · [Run locally](#run-locally)

## How FitSensAI uses Sarvam

| Product or model | What it does in FitSensAI |
| --- | --- |
| Saaras v4 | Transcribes spoken meals and workout requests and detects the spoken language. |
| Sarvam 105B | Estimates macros, ranks meal ideas against remaining targets and builds strength plans from the exercise catalog. |
| Sarvam Translate | Translates meal summaries and exercise instructions into the requested Indian language. |
| Bulbul v4 Flash | Reads meal summaries and exercise form cues aloud. |
| Gemma 4 via Sarvam Token Factory | Identifies foods and approximate portions in a meal photo before macro estimation. |
| Sarvam Document AI Extract | Reads a nutrition label and its serving basis so you can adjust the amount eaten. |

## Try FitSensAI as a guest

Visit the [public tour](https://fitsensai.onrender.com/) to adjust a sample meal, rotate three exercise guides and explore example meals in 11 languages. These demos run in the browser without a microphone, an account or AI calls. Signed-in visitors go straight to their dashboard.

Choose **Try as a guest** below **Sign in with Google** to open the dashboard for a temporary visit. Sign in with Google to keep your history. The **Try voice logging** shortcut in the Sarvam walkthrough takes guests straight to the meal recorder.

1. **Describe lunch.** On **Today**, tap **Record meal** and say “Maine lunch mein do roti, ek katori dal aur ek glass chaas liya.” Pause for two seconds. To skip the microphone, choose **Type meal**, enter the same sentence and tap **Review macros**.
2. **Check the portions.** Change the roti quantity from 2 to 1 and watch the calorie and macro estimates update. Use **Edit details** to correct individual values. Tap **Add to log** and check the daily totals on **Today**.
3. **Explore a workout.** Open **Workout → Browse all**, search for “bench press” and select **Dumbbell bench press**. Drag to rotate the 3D guide. Pick a language and tap **Hear form** to listen to the instructions.

To build a full routine, [plan a workout](#plan-or-log-a-workout) by voice or muscle group. To try the camera, [scan a meal or nutrition label](#scan-a-meal-or-nutrition-label).

## Set daily goals

On your first sign-in, choose **Lose weight**, **Build muscle** or **Maintain weight**. Review the calculator’s estimates or enter your own targets, optionally choose a meal preference, then select **Save goals**. **Skip for now** opens the dashboard. You can always return to **Daily goals**.

Guests start with illustrative targets of 2,000 kcal, 120 g protein, 245 g carbs and 60 g fat. These examples are not personalised. Choose **Personalise my goals** to replace them for the rest of the guest visit.

## Log a meal by voice

With Sarvam configured, tap **Record meal**, describe your food, then pause for about two seconds. Supported browsers detect the pause locally and send the recording for transcription. You can also tap **Stop & review** at any time, especially in noisy places. Recordings are limited to 30 seconds and require microphone access on HTTPS or localhost.

Tap **Stop audio** while the spoken summary is loading or playing to silence just this reply. Tap **Hear it** to replay it from the beginning. To turn off automatic replies for future recordings, open **Voice & languages** and uncheck **Reply out loud**.

Review the Saaras transcript and the estimated calories, protein, carbs and fat for each item. Choose **Edit description** to correct the text and get new estimates. To reuse a corrected estimate, open **Edit details** and select **Use these numbers for this food next time** before you tap **Add to log**.

## Scan a meal or nutrition label

On **Today**, tap **Scan meal** or **Scan label** under **What did you eat?** Take or choose a photo and tap **Review macros**. Edit the portions and values, then tap **Add to log**.

- **Scan meal** uses Gemma 4 through Sarvam Token Factory to identify visible foods and estimate portions. Sarvam 105B estimates macros, with your saved values applied to matching foods.
- **Scan label** uses Sarvam Document AI Extract to read calories, protein, carbohydrates and fat from a single column. Check the serving basis and enter the amount you ate. For example, if the label gives values per 100 g and you ate 35 g, change the quantity to 35.

Both modes use `SARVAM_API_KEY`. The browser resizes the photo before sending it for analysis. FitSensAI stores the confirmed meal details and discards the image.

## What you can track

- **Nutrition goals.** Set daily targets and follow your calorie and macro totals as you log meals. Optional calorie carry-over adjusts the next day’s calorie target.
- **Meal coach.** Choose Veg, Veg + egg, or Non-veg. Sarvam 105B ranks meal ideas from a diet-filtered catalog using your saved meals and remaining daily targets.
- **Workout planner.** Plan a strength, cardio or combined workout, explore each movement in 3D and log what you completed.
- **Activity.** Log an exercise and its duration for a calorie-burn estimate, or enter the reading from your watch. The Activity section displays these calories separately from your food target.
- **Progress.** Record weigh-ins, view your weight trend and see 14 days of calorie intake. After you log at least three of the last seven completed days, the Progress page compares your average intake with your target.

Each account has its own log, goals and saved foods. In **Account**, you can change the theme, turn off Hinglish meal reactions or delete your data.

## Plan or log a workout

Open **Workout** and tap a muscle group. Pick your time and experience level, then tap **Show exercises**. The planner remembers these choices in the current browser tab. Open **Full gym · Change** to adjust equipment or exclude a movement.

For a voice plan, tap **Record request** and say something like “Aaj chest aur triceps, full gym, 30 minutes.” Pause for two seconds or tap **Stop & create workout**. Supported browsers detect the pause on your device. Saaras transcribes the request and Sarvam 105B builds the plan. Choose **Edit request** on the result to correct the transcript and try again. **Type instead** accepts the same descriptions.

**Stretch before this workout** opens one or two dynamic warm-ups matched to your session. Tap a warm-up for its 3D guide and spoken instructions.

Choose **Cardio**, then pick where you are (gym or home), the minutes and the effort. The app fills your time with a random mix of up to four different activities. At the gym it can use indoor cycling, an incline treadmill walk, a treadmill run, the elliptical, skipping, jumping jacks, high knees and shadow boxing. At home it uses only skipping and the bodyweight moves, which you do for 40 seconds on and 20 seconds off. Choose **New variation** for a different mix. To do one activity only, type or say it, for example “15 minutes of skipping.” To combine lifting and cardio, type or say “20 minutes of chest, then 10 minutes of easy cardio.” The cardio finisher appears after the lifts. When logging, you can change the minutes for each activity, and setting an activity to 0 removes it. Each activity counts toward calories at its own rate.

New plans and swaps use exercises with 3D guides. Tap a movement to see the animation and form cue. Choose a language and tap **Hear form** to hear the exercise name and its instructions. Matching saved routines with 3D guides are reused automatically. Choose **New variation** to request another plan.

- **Log this workout** lets you check off exercises and edit sets, reps and minutes when you finish.
- **Estimated calories** update with your minutes, saved weight and training type. Voice logging can recognize a circuit or explicitly vigorous lifting. Open **Adjust estimate or enter watch calories** to correct the type or use a watch reading. You can save without a weight. Estimates use total session energy from the [Adult Compendium of Physical Activities](https://pacompendium.com/conditioning-exercise/).
- **Already trained? Quick log** lets you enter a session from scratch. Review it before saving to Activity. You can edit it later or export completed exercises as CSV.

Set `SARVAM_API_KEY` for voice, planning and spoken cues, even if meals use Gemini. Manual logging, browsing the exercise library and training from saved routines work without AI calls.

### Explore an exercise in 3D

Open **Workout → Browse all** and search by exercise name, muscle or equipment. Tap a movement to open its 3D guide. Drag to rotate, pinch to zoom, slow down playback, switch body models or highlight a muscle. **Compare form** demonstrates common mistakes. Choose **Show correct form** to see the correction from the same angle. These are illustrative animations. The player does not record or assess your own movement.

On wide screens the exercise list stays beside the 3D guide. The first exercise opens automatically. Choose another exercise to switch the preview. On smaller screens, tap an exercise to open its guide in a dialog.

The browser loads one movement at a time from FitSensAI. If playback fails, use **Retry 3D** or follow the form cue. Quick log, history and previously saved routines still support movements that have only written and spoken cues.

<details>
<summary>3D asset credits and rebuild instructions for contributors</summary>

The [exercise mapping](app/exercise_3d.json) associates stable FitSensAI IDs with 52 movements from [TalktoFit 3D Exercises](https://github.com/cihataykas/talktofit-3d-exercises/tree/f28f0b3bc43bdb826dd366a48aceba1b00261d20). The [MIT notices](app/static/exercises-3d/LICENSES.txt) cover the player and exercise assets by Mustafa Cihat Aykaş, gym3d equipment by devteamdrew and Three.js. See the [upstream asset provenance](https://github.com/cihataykas/talktofit-3d-exercises/blob/f28f0b3bc43bdb826dd366a48aceba1b00261d20/PROVENANCE.md).

The compiled module and selected assets are already included. To rebuild them after changing the mapping, use a separate checkout and Node.js 22 or newer. From the FitSensAI root, run

```bash
git clone https://github.com/cihataykas/talktofit-3d-exercises.git ../fit-3d-source
git -C ../fit-3d-source checkout --detach f28f0b3bc43bdb826dd366a48aceba1b00261d20
npm install --prefix ../fit-3d-source/web --registry=https://registry.npmjs.org --ignore-scripts --save-exact three@0.188.0 esbuild@0.25.12
uv run python scripts/build_exercises_3d.py ../fit-3d-source
```

Review equipment, posture and movement against the existing guide for each new mapping. The build copies the files referenced by both body variants. If removing mappings, review unused clips and shared assets separately.

</details>

## Languages

Log meals in English or any of these 10 Indian languages, in their own script, in English letters, or mixed with English:

**Hindi, Bengali, Tamil, Telugu, Kannada, Malayalam, Marathi, Gujarati, Punjabi and Odia.**

- **Speaking:** Saaras v4 detects the language by itself, so there is no language picker.
- **Typing:** Sarvam 105B reads the meal in any of these languages. It always returns English dish names (“Sambar”, “Machher jhol”), so a food you saved once matches whichever language you log it in next time.
- **Talking back:** after a recording, Sarvam Translate puts FitSensAI's answer into the language Saaras heard, and Bulbul v4 speaks it. The answer is built from what the review sheet shows (dish names, portions and calories) and your totals for the day. It doesn't repeat the transcript. If Saaras isn't sure of the language, the answer is in English. Each answer is made once and kept, so **Hear it** doesn't call Sarvam again.

To check all ten against the live Sarvam API with one sample meal each (10 small requests, a few paise), run:

```bash
uv run python -m scripts.check_languages
```

It prints what FitSensAI would log for each language. This is the output of a real run on 26 December 2026 (estimates can vary a little from run to run):

| Language | Typed | Logged by FitSensAI |
| --- | --- | --- |
| Hindi | दो रोटी, एक कटोरी दाल और एक गिलास छाछ | 2 piece Roti (200 kcal), 1 katori Dal (150 kcal), 1 glass Chaas (40 kcal) |
| Bengali | এক প্লেট ভাত, মাছের ঝোল আর একটা সেদ্ধ ডিম | 1 plate Cooked rice (150 kcal), 1 plate Machher jhol (90 kcal), 1 piece Boiled egg (78 kcal) |
| Tamil | மூன்று இட்லி, ஒரு கிண்ணம் சாம்பார் மற்றும் தேங்காய் சட்னி | 3 piece Idli (360 kcal), 1 katori Sambar (120 kcal), 1 katori Coconut chutney (210 kcal) |
| Telugu | రెండు దోశలు, అల్లం పచ్చడి మరియు ఒక కప్పు కాఫీ | 2 piece Dosa (320 kcal), 1 katori Ginger chutney (60 kcal), 1 cup Coffee (45 kcal) |
| Kannada | ಒಂದು ಪ್ಲೇಟ್ ಬಿಸಿಬೇಳೆಬಾತ್ ಮತ್ತು ಒಂದು ಲೋಟ ಮಜ್ಜಿಗೆ | 1 plate Bisi bele bath (280 kcal), 1 glass Majjige (72 kcal) |
| Malayalam | രണ്ട് അപ്പവും ഒരു പാത്രം മുട്ടക്കറിയും | 2 piece Appam (200 kcal), 1 bowl Egg curry (180 kcal) |
| Marathi | एक प्लेट पोहे आणि एक कप चहा | 1 plate Poha (280 kcal), 1 cup Tea with milk and sugar (70 kcal) |
| Gujarati | બે થેપલા, એક વાટકી દહીં અને એક કપ ચા | 2 piece Thepla (440 kcal), 1 katori Dahi (75 kcal), 1 cup Chaa (80 kcal) |
| Punjabi | ਦੋ ਆਲੂ ਪਰਾਠੇ ਅਤੇ ਇੱਕ ਗਲਾਸ ਲੱਸੀ | 2 piece Aloo paratha (400 kcal), 1 glass Lassi (120 kcal) |
| Odia | ଗୋଟିଏ ପ୍ଲେଟ ପଖାଳ ଭାତ ଓ ଆଳୁ ଭଜା | 1 plate Pakhala bhata (260 kcal), 1 plate Aloo bhaja (180 kcal) |

## Run locally

You’ll need Python 3.12 or later, uv and an API key for meal estimates. The app uses SQLite locally.

```bash
git clone https://github.com/ThePoliteWolf/fitsensai.git
cd fitsensai
uv sync
cp -n .env.example .env
```

In `.env`, set `SESSION_SECRET` to a random value and fill in `SARVAM_API_KEY`. The example selects `LLM_PROVIDER=sarvam` and `SARVAM_MODEL=sarvam-105b`. To use Gemini, set `LLM_PROVIDER=gemini` and fill in `GEMINI_API_KEY`. [Get a Sarvam key](https://indus.sarvam.ai/key-management) or [get a Gemini key](https://aistudio.google.com/apikey).

```bash
uv run uvicorn app.main:app_factory --factory --reload
```

Open [the local app](http://127.0.0.1:8000). With the Google settings empty and secure cookies disabled, choose **Local email sign-in** and enter a development email.

For a local preview without OAuth credentials, set `PREVIEW_LIVE_GOOGLE=true` to show **Sign in with Google**. This opens the hosted FitSensAI app and signs you in there. Guest sessions and the local email sign-in in the footer stay on your machine. Configured Google credentials always take precedence.

## Set up Google sign-in

Create a web application OAuth client in Google Cloud and configure its consent screen. Register the exact callback URL for each environment, such as `http://localhost:8000/auth/google/callback` for development or `https://YOUR-HOST/auth/google/callback` for a hosted instance. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `PUBLIC_URL` for that environment. [Google Cloud Console](https://console.cloud.google.com/)

## Deployment

The app uses FastAPI, HTMX, Tailwind CSS and SQLAlchemy. The included [Render blueprint](render.yaml) installs [the pinned dependencies](requirements.txt), starts Uvicorn, enables secure cookies and generates a session secret.

Every script and stylesheet is served by the app itself, and a strict Content-Security-Policy blocks anything else (see [security_headers.py](app/security_headers.py)). Tailwind is compiled ahead of time: after adding or changing classes, run `scripts/build_css.sh` (needs Node.js) and commit `app/static/tailwind.css`. The tests fail if the committed CSS is out of date.

1. Provision PostgreSQL, for example on Neon, and set `DATABASE_URL` to its direct connection string.
2. Create a Render service from the blueprint. Set `PUBLIC_URL` to its assigned HTTPS URL and register that URL with `/auth/google/callback` appended in your Google OAuth client. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
3. Supply `SARVAM_API_KEY` in the Render dashboard. The blueprint selects Sarvam 105B for meal estimates and Saaras v4 for recordings. The same key covers Sarvam Translate and Bulbul v4 for the spoken answers after a recording.
4. Open the service URL and sign in. The blueprint calls the app's public `/healthz` endpoint every 10 minutes while the app is running. Set `KEEP_AWAKE_MINUTES=0` to let the service sleep when idle.

Set `ALLOWED_EMAILS` to a comma-separated invite list to restrict sign-ups. The landing page also offers **Try it as a guest**. A guest visit and its data are deleted after `GUEST_HOURS` (default 24; 0 switches guests off), at most `MAX_GUESTS` (default 50) can exist at once, and guests ignore `ALLOWED_EMAILS` and `MAX_USERS`. Guests share the same hourly AI limits, including the app-wide cap. Use `MAX_USERS` to cap accounts and `AI_LOOKUPS_PER_HOUR` to set each person’s separate hourly limits for macro estimates, voice transcriptions, and coach requests. `AI_LOOKUPS_PER_HOUR_TOTAL` (default 150) caps AI requests per hour for everyone together, which limits how much of your Sarvam credit can be spent in an hour.

### Admin dashboard

Set `ANALYTICS_ADMIN_EMAIL` to one Google email in your hosting environment, then restart the service. Sign out and sign back in with that Google account. Open **Account → Admin dashboard** or visit `/admin`. Leaving the setting blank disables both access and activity tracking. The separate `ADMIN_EMAIL` setting is only for legacy data ownership.

The dashboard shows aggregate counts for registered accounts, new registrations today, daily active users and unique users over the last 7 and 30 calendar days. Unexpired guest sessions appear separately. Local development accounts are excluded.

Tracking begins when enabled. A signed-in visit to the app counts once per account per calendar day in `TIMEZONE` (default `Asia/Kolkata`). Public pages, health checks and the admin dashboard do not count. The activity table stores only account IDs and dates. Visits clear entries older than the 30-day window, and deleting an account removes its activity history.

## Use on your phone

Open the hosted app in Safari on iPhone and choose **Share → Add to Home Screen**. In Chrome on Android, choose **Install app** or **Add to Home screen**. The installed app needs an internet connection.

## Run the tests

```bash
uv run pytest
```

The suite uses mocked AI and Google responses.
