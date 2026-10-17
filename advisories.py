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


def get_advisories(band: str) -> list[str]:
    return ADVISORIES.get(band, ["Follow official local public-health guidance."])
