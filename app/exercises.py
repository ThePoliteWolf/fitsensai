"""Stable exercise IDs for routines and logs, with matching 3D movement IDs where available."""
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Exercise:
    id: int
    name: str
    group: str
    equipment: str
    cue: str
    advanced: bool = False  # needs prior experience


EXERCISES = {x.id: x for x in (
    Exercise(73, "Barbell bench press", "Chest", "Barbell + bench", "Use a spotter or safeties. Keep your feet planted and lower the bar under control.", True),
    Exercise(75, "Dumbbell bench press", "Chest", "Dumbbells + bench", "Keep both feet planted. Press the weights up together and lower them slowly."),
    Exercise(135, "Pec deck fly", "Chest", "Machine", "Keep your back against the pad. Bring your arms together and return slowly."),
    Exercise(185, "Decline bench press", "Chest", "Barbell + bench", "Use a spotter and a decline bench with leg supports. Keep your wrists over your elbows.", True),
    Exercise(237, "Incline cable fly", "Chest", "Cable + bench", "Keep a soft bend in your elbows. Sweep both handles together over your chest."),
    Exercise(238, "Dumbbell fly", "Chest", "Dumbbells + bench", "Use light weights. Keep your elbows softly bent and stop at a comfortable depth.", True),
    Exercise(323, "Cable crossover", "Chest", "Cable", "Keep your torso steady and draw the handles together in a gentle arc."),
    Exercise(537, "Incline dumbbell press", "Chest", "Dumbbells + bench", "Keep your back on the inclined pad. Press both weights up together."),
    Exercise(538, "Incline barbell press", "Chest", "Barbell + bench", "Use a spotter or safeties. Lower slowly toward your upper chest and press up.", True),
    Exercise(10001, "Push-up", "Chest", "Bodyweight", "Keep your body in one line. Lower your chest and push the floor away."),
    Exercise(10002, "Wall push-up", "Chest", "Bodyweight", "Place your hands on a stable wall. Bend your elbows slowly and press back."),
    Exercise(81, "Single-arm dumbbell row", "Back", "Dumbbells + bench", "Brace one hand on the bench. Pull your elbow toward your hip. Repeat on the other side."),
    Exercise(83, "Bent-over barbell row", "Back", "Barbell", "Hinge at the hips. Keep your back steady and pull toward your lower ribs.", True),
    Exercise(84, "Underhand barbell row", "Back", "Barbell", "Keep your palms facing forward. Row toward your waist without swinging.", True),
    Exercise(152, "Chin-up", "Back", "Pull-up bar", "Use an underhand grip. Pull up smoothly without swinging and lower slowly.", True),
    Exercise(301, "Back extension", "Back", "Machine", "Hinge at your hips. Return to a straight line with your legs without arching back.", True),
    Exercise(394, "Seated cable row", "Back", "Cable", "Keep your torso still and draw the handle toward your waist."),
    Exercise(475, "Pull-up", "Back", "Pull-up bar", "Use a stable bar and an overhand grip. Pull up without kicking and lower with control.", True),
    Exercise(513, "T-bar row", "Back", "Machine", "Keep your torso steady. Pull the handles toward your lower ribs.", True),
    Exercise(2669, "Bent-over dumbbell row", "Back", "Dumbbells", "Hinge at your hips and draw both elbows back. Lower without rounding your back."),
    Exercise(82, "Seated reverse fly", "Shoulders", "Dumbbells + bench", "Sit on a bench and hinge forward. With light weights, open your arms out to your sides."),
    Exercise(256, "Seated front raise", "Shoulders", "Dumbbells + bench", "Raise the weights in front to shoulder level without swinging."),
    Exercise(348, "Lateral raise", "Shoulders", "Dumbbells", "Use light weights and soft elbows. Raise your arms out to shoulder level."),
    Exercise(566, "Seated barbell press", "Shoulders", "Barbell + bench", "Use a rack and safeties. Keep your ribs down while pressing the bar overhead.", True),
    Exercise(567, "Seated dumbbell press", "Shoulders", "Dumbbells + bench", "Keep your feet grounded. Press both weights up without arching your back."),
    Exercise(571, "Barbell shrug", "Shoulders", "Barbell", "Keep your arms straight. Lift your shoulders and lower without rolling them."),
    Exercise(572, "Dumbbell shrug", "Shoulders", "Dumbbells", "Lift your shoulders straight up. Pause and lower with control."),
    Exercise(91, "Barbell curl", "Biceps", "Barbell", "Keep elbows close to your torso and curl without rocking back."),
    Exercise(92, "Dumbbell curl", "Biceps", "Dumbbells", "Keep upper arms still. Curl the weights toward your shoulders."),
    Exercise(95, "Cable curl", "Biceps", "Cable", "Keep your elbows by your sides. Curl the low cable handle up slowly."),
    Exercise(272, "Hammer curl", "Biceps", "Dumbbells", "Keep your palms facing each other throughout each curl."),
    Exercise(275, "Cable hammer curl", "Biceps", "Cable", "Hold the rope with palms facing each other. Keep elbows still as you curl."),
    Exercise(465, "Preacher curl", "Biceps", "Barbell + bench", "Rest your upper arms on the preacher pad and lower the bar slowly."),
    Exercise(76, "Close-grip bench press", "Triceps", "Barbell + bench", "Use a spotter or safeties. Keep elbows close and wrists stacked over elbows.", True),
    Exercise(211, "Overhead dumbbell extension", "Triceps", "Dumbbells", "Hold one light dumbbell securely. Keep your upper arms steady as you straighten your elbows."),
    Exercise(246, "Lying EZ-bar extension", "Triceps", "Barbell + bench", "Use a light EZ bar and a spotter. Keep upper arms still and move at the elbows.", True),
    Exercise(655, "Dumbbell kickback", "Triceps", "Dumbbells + bench", "Support one hand on the bench. Keep your upper arm still as you extend your elbow. Repeat on both sides."),
    Exercise(660, "Cable bar pushdown", "Triceps", "Cable", "Hold your elbows by your sides and press the bar down without leaning on it."),
    Exercise(1900, "Rope pushdown", "Triceps", "Cable", "Keep your upper arms still and separate the rope ends as you press down."),
    Exercise(206, "Walking dumbbell lunge", "Legs", "Dumbbells", "Step forward and lower under control. Push through your front foot and alternate legs."),
    Exercise(257, "Barbell front squat", "Legs", "Barbell", "Use a rack with safeties. Keep your elbows high and your feet grounded.", True),
    Exercise(365, "Lying leg curl", "Legs", "Machine", "Keep hips against the pad. Curl your heels toward you and return slowly."),
    Exercise(366, "Seated leg curl", "Legs", "Machine", "Align knees with the pivot. Draw your heels down without lifting your hips."),
    Exercise(367, "Standing leg curl", "Legs", "Machine", "Keep hips still. Curl one heel back slowly and repeat on the other leg."),
    Exercise(375, "Leg press", "Legs", "Machine", "Keep your back supported and feet flat. Let your knees track in line with your toes."),
    Exercise(507, "Dumbbell Romanian deadlift", "Legs", "Dumbbells", "With soft knees, push your hips back and keep the weights close to your legs.", True),
    Exercise(590, "Seated calf raise", "Legs", "Machine", "Raise your heels smoothly. Pause at the top and lower without bouncing."),
    Exercise(615, "Barbell back squat", "Legs", "Barbell", "Set the rack safeties. Keep your feet planted as you bend the hips and knees together.", True),
    Exercise(10003, "Bodyweight squat", "Legs", "Bodyweight", "Sit down and back to a comfortable depth. Push through both feet to stand."),
    Exercise(10004, "Reverse lunge", "Legs", "Bodyweight", "Step back and bend both knees. Return to standing and alternate sides."),
    Exercise(167, "Supported crunch", "Core", "Bench", "Rest your calves on the bench. Lift your shoulders slightly without pulling your neck."),
    Exercise(171, "Incline crunch", "Core", "Bench", "Secure your feet on the bench. Curl your upper back slowly without pulling your neck.", True),
    Exercise(377, "Lying leg raise", "Core", "Bodyweight", "Keep your lower back in contact with the floor. Only lower your legs as far as you can control."),
    Exercise(576, "Cross-body crunch", "Core", "Bodyweight", "Bring one shoulder toward the opposite knee. Keep your neck relaxed and alternate sides."),
    Exercise(957, "Bird dog", "Core", "Bodyweight", "From hands and knees, reach opposite arm and leg out. Keep hips level and alternate sides."),
    Exercise(1091, "Plank shoulder taps", "Core", "Bodyweight", "From a high plank, tap the opposite shoulder. Alternate hands while keeping your hips still."),
)}

MOTIONS = {int(key): slug for key, slug in json.loads(Path(__file__).with_name("exercise_3d.json").read_text()).items()}
GROUPS = sorted({e.group for e in EXERCISES.values()})


@dataclass(frozen=True)
class CardioOption:
    """One plannable cardio choice. METs are gross values from the 2024 Adult Compendium."""
    guide: Exercise
    met: dict[str, float]  # by effort: "Easy" and "Moderate"
    activity: str  # activity type for a session that is only this cardio
    circuit: tuple[int, ...] = ()  # guides done in turn, 40 s on and 20 s rest; empty for one steady movement


CIRCUIT_MOVES = (
    Exercise(12101, "Jumping jacks", "Cardio", "Bodyweight",
             "Land softly with your knees in line with your toes. Bring your arms fully overhead on each jump."),
    Exercise(12102, "High knees", "Cardio", "Bodyweight",
             "Stay tall and drive your knees toward hip height. Pump your arms and land lightly on the balls of your feet."),
    Exercise(12103, "Shadow boxing", "Cardio", "Bodyweight",
             "Keep your hands up by your face and your knees soft. Punch with control and bring each hand back to guard."),
)

# The one place to add cardio: planning, logging, calories, the AI prompts and validation all read it.
CARDIO = {option.guide.id: option for option in (
    CardioOption(Exercise(12001, "Indoor cycling", "Cardio", "Stationary bike",
                          "Adjust the saddle so your knee stays slightly bent at the bottom of the stroke. Pedal smoothly."),
                 {"Easy": 3.5, "Moderate": 5.0}, "cycling"),  # 01210, 01216
    CardioOption(Exercise(12002, "Incline treadmill walk", "Cardio", "Treadmill",
                          "Start at a comfortable walking speed. Look ahead and take natural steps as you adjust the incline."),
                 {"Easy": 3.5, "Moderate": 5.3}, "walking"),
    CardioOption(Exercise(12003, "Treadmill run", "Cardio", "Treadmill",
                          "Walk for a few minutes, then speed up gradually. Land with your feet under your hips and keep your chest tall."),
                 {"Easy": 6.5, "Moderate": 8.5}, "running"),  # 12028 (4 mph), 12030 (5 mph)
    # The Compendium has no light elliptical row, so Easy uses light stationary cycling (01210).
    CardioOption(Exercise(12004, "Elliptical", "Cardio", "Elliptical trainer",
                          "Stand tall and let your legs do the work. Hold the handles lightly and keep your knees in line with your toes."),
                 {"Easy": 3.5, "Moderate": 5.0}, "other"),  # 01210, 02048
    CardioOption(Exercise(12005, "Skipping", "Cardio", "Jump rope",
                          "Keep your elbows close and turn the rope with your wrists. Jump just high enough and land softly."),
                 {"Easy": 8.3, "Moderate": 11.8}, "other"),  # 15552, 15551
    CardioOption(Exercise(12006, "Home cardio circuit", "Cardio", "No equipment",
                          "Do each move for 40 seconds, then rest for 20 seconds. Repeat the round until your time is up."),
                 {"Easy": 5.0, "Moderate": 7.5}, "hiit", tuple(move.id for move in CIRCUIT_MOVES)),  # 02035, 02040
)}

# These guides have duration-based instructions and do not belong in the strength set/rep catalog.
EXTRA_GUIDES = {ex.id: ex for ex in (
    *CIRCUIT_MOVES,
    *(option.guide for option in CARDIO.values()),
    Exercise(11001, "Arm circles", "Warm-up", "Bodyweight",
             "Extend your arms to the sides. Make small, slow circles in each direction within a comfortable range."),
    Exercise(11002, "Front-to-back leg swings", "Warm-up", "Bodyweight",
             "Use a stable support for balance. Gently swing one leg forward and back, then switch sides."),
    Exercise(11003, "Open-book rotations", "Warm-up", "Bodyweight",
             "Lie on your side with your knees bent and stacked. Open your top arm slowly, then return. Switch sides."),
    Exercise(11004, "Hip circles", "Warm-up", "Bodyweight",
             "Stand with soft knees. Slowly trace a small circle with your hips, then reverse direction."),
)}
GUIDES = EXERCISES | EXTRA_GUIDES
WARMUPS = {
    "Chest": 11001, "Shoulders": 11001, "Biceps": 11001, "Triceps": 11001,
    "Back": 11003, "Core": 11004, "Legs": 11002, "Cardio": 11002,
}
