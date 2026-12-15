import re

LANGS = ["English", "Hindi", "Bengali", "Hinglish", "Banglish"]


def language(t, default="English"):
    if re.search("[ঀ-৿]", t):
        return "Bengali"
    if re.search("[ऀ-ॿ]", t):
        return "Hindi"
    if re.search(
        r"\b(amar|abar|jol|hoyeche|thik|kol|taka|apotti|cholchhe|lagbe|dorkar|ekhono|porchhe)\b",
        t,
    ):
        return "Banglish"
    if re.search(r"\b(kal|mujhe|chahiye|phir|hai|theek|gaya|paise|nahi|raha)\b", t):
        return "Hinglish"
    if re.search(r"\b(i|works|the|my|again|please|need|help|charge|leaking)\b", t):
        return "English"
    return default


def intent(t):
    t = t.lower()
    for kind, pattern in [
        ("danger", "sparks?|fire|shock|gas leak|smoke|আগুন|आग|dhua"),
        ("dispute", "charge|bill|dispute|refund|overpaid|আপত্তি|টাকা|पैसे|शुल्क|apotti|paise"),
        ("human", "agent|human|operator|support|মানুষ|इंसान"),
        ("unclear", "different|unrelated|another tap|new fault|অন্য|दूसरा|alag|onno"),
        (
            "again",
            "again|still|not fixed|not work|leak|আবার|হচ্ছে|চলছে না|ফির|फिर|नहीं|phir|abar|ekhono|nahi",
        ),
        ("fixed", "fixed|works|resolved|ঠিক হয়েছে|ठीक हो|thik hoyeche|theek ho"),
    ]:
        if re.search(pattern, t):
            return kind
    return "unknown"


COPY = {
    "alternatives": [
        "Please choose another professional or time, or contact support.",
        "दूसरा पेशेवर या समय चुनें, या सहायता लें।",
        "অন্য পেশাদার বা সময় বাছুন, অথবা সহায়তা নিন।",
        "Dusra professional ya samay chunein, ya support lein.",
        "Onno professional ba somoy bachhun, ba support nin.",
    ],
    "confirmation": [
        "Visit confirmed with",
        "विज़िट पक्की हुई",
        "ভিজিট নিশ্চিত হয়েছে",
        "Visit confirm hai",
        "Visit confirm hoyeche",
    ],
    "reminder": [
        "Your appointment is coming up.",
        "आपकी विज़िट का समय पास है।",
        "ভিজিটের সময় হয়ে আসছে।",
        "Visit ka samay paas hai.",
        "Visit er somoy hoye aschhe.",
    ],
    "Covered": [
        "Your repair is covered. Would you like one free return visit?",
        "आपकी मरम्मत गारंटी में है। क्या आप एक मुफ़्त विज़िट चाहेंगे?",
        "গ্যারান্টি রয়েছে। বিনামূল্যে আরেকবার আসার ব্যবস্থা করব?",
        "Guarantee valid hai. Ek free visit book karein?",
        "Guarantee ache. Ekta free visit book korbo?",
    ],
    "Escalated": [
        "I’ve requested human support. Your case details are saved.",
        "आपकी जानकारी सहेज ली है। सहायता टीम को अनुरोध भेजा है।",
        "আপনার তথ্য রাখা হয়েছে। সাপোর্ট টিমকে জানিয়েছি।",
        "Details save hain. Support team ko request bheji hai.",
        "Details save ache. Support team ke janiyechi.",
    ],
    "Awaiting feedback": [
        "Thanks for confirming. How was the service, from 1 to 5?",
        "सेवा को 1 से 5 तक रेट करें।",
        "পরিষেবাকে ১ থেকে ৫ এর মধ্যে কত দেবেন?",
        "Service ko 1 se 5 tak rate karein.",
        "Service ke 1 theke 5 er modhye koto deben?",
    ],
    "Check outcome": [
        "Did the visit fix the issue?",
        "क्या समस्या ठीक हुई?",
        "সমস্যা কি মিটেছে?",
        "Problem theek hui?",
        "Samasya thik hoyeche?",
    ],
    "Review coverage": [
        "The guarantee has expired. Would you like to speak to support?",
        "गारंटी समाप्त हो गई है। सहायता चाहिए?",
        "গ্যারান্টি শেষ হয়েছে। সহায়তা চাইবেন?",
        "Guarantee khatam hai. Support chahiye?",
        "Guarantee shesh. Support lagbe?",
    ],
    "Resolved": [
        "Thanks. Your request is closed.",
        "धन्यवाद। अनुरोध बंद है।",
        "ধন্যবাদ। অনুরোধ বন্ধ করা হয়েছে।",
        "Thanks, request close ho gayi.",
        "Dhonnobad, request bondho hoyeche.",
    ],
    "unknown": [
        "Is it fixed, the same issue, or do you need a person?",
        "समस्या ठीक हुई, वही दिक्कत है या मदद चाहिए?",
        "ঠিক হয়েছে, একই সমস্যা, নাকি সহায়তা চান?",
        "Theek hua, wahi issue ya help chahiye?",
        "Thik hoyeche, eki samasya naki help lagbe?",
    ],
}


def reply(c, code=None):
    return COPY[code or c["status"]][LANGS.index(c["language"])]
