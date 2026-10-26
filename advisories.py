"""Informational public-health guidance for the demo's project risk bands."""

ADVISORIES = {
    "Low": ["Drink water regularly, especially during outdoor activity."],
    "Moderate": ["Take breaks in shade and keep water accessible.",
                 "Check on children, older adults, and people working outdoors."],
    "High": ["Limit strenuous activity during the hottest part of the day.",
             "Outdoor workers should take frequent shaded breaks and use water.",
             "Check on people at higher risk and follow local health guidance."],
    "Very High": ["Avoid strenuous outdoor activity where possible.",
                  "Use shaded or cooled spaces; ensure workers have rest and water.",
                  "Follow official local heat alerts and identify nearby cooling options."],
    "Extreme": ["Avoid outdoor exertion where possible and move to a cool place.",
                "Activate local heat-response plans and follow official instructions.",
                "Seek urgent medical help for signs of heat illness."],
}

ADVISORIES_HI = {
    "Low": ["बाहरी गतिविधि के दौरान नियमित रूप से पानी पिएँ।"],
    "Moderate": ["छाया में विराम लें और पानी पास रखें।", "बच्चों, बुज़ुर्गों और बाहर काम करने वालों का हाल पूछें।"],
    "High": ["दिन के सबसे गर्म समय में कठिन गतिविधि सीमित करें।", "बाहरी काम के दौरान बार-बार छाया में विराम और पानी लें।", "जोखिम वाले लोगों का ध्यान रखें और स्थानीय स्वास्थ्य सलाह मानें।"],
    "Very High": ["जहाँ संभव हो कठिन बाहरी गतिविधि से बचें।", "छायादार या ठंडी जगह पर रहें; कामगारों को विश्राम और पानी दें।", "आधिकारिक स्थानीय गर्मी चेतावनियों का पालन करें।"],
    "Extreme": ["जहाँ संभव हो बाहर मेहनत से बचें और ठंडी जगह पर जाएँ।", "स्थानीय गर्मी-प्रतिक्रिया योजना और आधिकारिक निर्देशों का पालन करें।", "गर्मी से बीमारी के लक्षण हों तो तुरंत चिकित्सा सहायता लें।"],
}


def get_advisories(band: str, language: str = "en") -> list[str]:
    source = ADVISORIES_HI if language == "hi" else ADVISORIES
    fallback = "स्थानीय आधिकारिक स्वास्थ्य सलाह का पालन करें।" if language == "hi" else "Follow official local public-health guidance."
    return source.get(band, [fallback])
