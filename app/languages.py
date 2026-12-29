"""The languages FitSensAI understands and speaks, in one place.

The home page, the sign-in page, scripts/check_languages.py and the spoken replies after a recording (talk_back.py)
all read this list, so they can never disagree about which languages are supported.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    name: str  # in English, e.g. "Tamil"
    native: str  # in its own script, e.g. "தமிழ்"
    html: str  # the HTML lang attribute, so screen readers pronounce `native` properly (WCAG 3.1.2)
    sarvam: str  # the code Sarvam's Translate and Bulbul APIs expect


INDIAN_LANGUAGES = (
    Language("Hindi", "हिंदी", "hi", "hi-IN"),
    Language("Bengali", "বাংলা", "bn", "bn-IN"),
    Language("Tamil", "தமிழ்", "ta", "ta-IN"),
    Language("Telugu", "తెలుగు", "te", "te-IN"),
    Language("Kannada", "ಕನ್ನಡ", "kn", "kn-IN"),
    Language("Malayalam", "മലയാളം", "ml", "ml-IN"),
    Language("Marathi", "मराठी", "mr", "mr-IN"),
    Language("Gujarati", "ગુજરાતી", "gu", "gu-IN"),
    Language("Punjabi", "ਪੰਜਾਬੀ", "pa", "pa-IN"),
    Language("Odia", "ଓଡ଼ିଆ", "or", "od-IN"),  # Sarvam writes Odia as od-IN; HTML uses the ISO code "or"
)
ENGLISH = Language("English", "English", "en", "en-IN")
SPOKEN = (ENGLISH, *INDIAN_LANGUAGES)  # what Bulbul can answer in (see talk_back)
BY_SARVAM_CODE = {language.sarvam: language for language in SPOKEN}

# Shared between the public tour and the language check script.
SAMPLE_MEALS = {
    "Hindi": "दो रोटी, एक कटोरी दाल और एक गिलास छाछ",
    "Bengali": "এক প্লেট ভাত, মাছের ঝোল আর একটা সেদ্ধ ডিম",
    "Tamil": "மூன்று இட்லி, ஒரு கிண்ணம் சாம்பார் மற்றும் தேங்காய் சட்னி",
    "Telugu": "రెండు దోశలు, అల్లం పచ్చడి మరియు ఒక కప్పు కాఫీ",
    "Kannada": "ಒಂದು ಪ್ಲೇಟ್ ಬಿಸಿಬೇಳೆಬಾತ್ ಮತ್ತು ಒಂದು ಲೋಟ ಮಜ್ಜಿಗೆ",
    "Malayalam": "രണ്ട് അപ്പവും ഒരു പാത്രം മുട്ടക്കറിയും",
    "Marathi": "एक प्लेट पोहे आणि एक कप चहा",
    "Gujarati": "બે થેપલા, એક વાટકી દહીં અને એક કપ ચા",
    "Punjabi": "ਦੋ ਆਲੂ ਪਰਾਠੇ ਅਤੇ ਇੱਕ ਗਲਾਸ ਲੱਸੀ",
    "Odia": "ଗୋଟିଏ ପ୍ଲେଟ ପଖାଳ ଭାତ ଓ ଆଳୁ ଭଜା",
}
