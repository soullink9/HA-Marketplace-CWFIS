"""The sentences CWFIS writes itself, in English and French: advice, reasons, and the summaries alerts are made of.

Home Assistant translates names, states and form text from translations/<language>.json, but an attribute holding a
whole sentence can't be: it reaches phones, speakers and dashboards exactly as it's written here. So these are kept
in both languages, and `Wording` picks the language and the units (miles or kilometres) from Home Assistant's own
settings, or from the language picked under Configure.

The French here and in translations/fr.json is AI-generated and may contain errors; the Configure form, the CWFIS
dashboard and the docs say so.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final

from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import DistanceConverter

from .const import DEFAULT_LANGUAGE

ACRES_PER_HECTARE = 2.47105
# Countries that usually tell the time with a 12-hour clock in English (French always uses the 24-hour clock).
TWELVE_HOUR_COUNTRIES = {"AU", "CA", "IN", "NZ", "PH", "US"}

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

# Every sentence and word, by language. Both languages have the same keys, and the same {placeholders} in each
# (tests/test_texts.py checks).
TEXTS: Final[dict[str, dict[str, str]]] = {
    "en": {
        # Smoke impact advice, by level: US AQI, then Canada's AQHI
        "advice_good": "Air quality is good. No action needed.",
        "advice_moderate": "Unusually sensitive people should consider less prolonged or heavy exertion outdoors.",
        "advice_unhealthy_sensitive": "People with heart or lung disease, older adults, children and pregnant people "
        "should cut back on time and heavy exertion outdoors. Consider closing windows and running an air purifier.",
        "advice_unhealthy": "Everyone should cut back on outdoor exertion, and sensitive groups should avoid it. Keep "
        "windows closed and run an air purifier or set the HVAC to recirculate.",
        "advice_very_unhealthy": "Everyone should avoid prolonged outdoor exertion, and sensitive groups should stay "
        "indoors. Keep windows closed, filter indoor air, and wear an N95 respirator outside.",
        "advice_hazardous": "Everyone should stay indoors with windows closed and filtered air. Wear an N95 respirator "
        "if you must go out.",
        "advice_low_risk": "Ideal air quality for outdoor activities.",
        "advice_moderate_risk": "At-risk people should consider reducing or rescheduling strenuous outdoor activities "
        "if they have symptoms. Others needn't change their plans unless they have symptoms.",
        "advice_high_risk": "At-risk people should reduce or reschedule strenuous outdoor activities, and children and "
        "older adults should take it easy. Everyone should cut back if they have symptoms. Keep windows closed and "
        "filter indoor air.",
        "advice_very_high_risk": "At-risk people, children and older adults should avoid strenuous activity outdoors, "
        "and everyone should reduce or reschedule it, especially with symptoms such as coughing or throat irritation. "
        "Stay indoors with filtered air.",
        # Fire threat advice, by level
        "advice_none": "No reported fire is close enough to matter here.",
        "advice_watch": "There's fire activity in the region. Stay informed and review your evacuation plan.",
        "advice_warning": "A fire is close. Be ready to leave: pack essentials, keep your vehicle fuelled and follow "
        "local authorities.",
        "advice_danger": "A fire is very close. Follow local authorities' instructions and be ready to leave "
        "immediately.",
        # Smoke impact summary: when the smoke is at its worst
        "smoke_worst_now": "PM2.5 is at its highest now, at {pm25} µg/m³",
        "smoke_peak": "PM2.5 peaks at {pm25} µg/m³ {when}",
        "smoke_now_only": "PM2.5 is {pm25} µg/m³ now",
        "today_at": "today at {time}",
        "tomorrow_at": "tomorrow at {time}",
        # Fire threat reasons
        "reason_fire": "{stage} fire {fire}, {distance} {direction}",
        "reason_perimeter": "Fire perimeter {distance} away",
        "reason_hotspot": "Satellite hotspot {distance} away (possibly an unreported fire)",
        "reason_fire_nearby": "1 active fire in the alert radius: {fire}, {distance} {direction}",
        "reason_fires_nearby": "{count} active fires in the alert radius, the nearest {fire}, {distance} {direction}",
        "reason_hotspot_nearby": "1 satellite hotspot in the alert radius",
        "reason_hotspots_nearby": "{count} satellite hotspots in the alert radius",
        "reason_fire_danger": "Fire danger is {danger}",
        "reason_none": "No active fires or hotspots in the alert radius",
        # Fire alert summaries. {place}: "fire QC 1, 26 mi NNW of Cottage"
        "place": "fire {fire}, {distance} {direction} of {zone}",
        "zone_home": "Home",
        "alert_new_fire_nearby": "New {place}: {stage}",
        "alert_new_fire_nearby_size": "New {place}: {stage}, {size}",
        "alert_stage_changed": "Now {stage}: {place}",
        "alert_fire_grew": "Grown from {previous_size} to {size}: {place}",
        "alert_fire_out": "Declared out: {place}",
        # Stages of control, and fire danger ratings
        "stage_OC": "out of control",
        "stage_BH": "being held",
        "stage_UC": "under control",
        "stage_unknown": "active",
        "danger_Low": "Low",
        "danger_Moderate": "Moderate",
        "danger_High": "High",
        "danger_Very high": "Very high",
        "danger_Extreme": "Extreme",
    },
    "fr": {
        "advice_good": "La qualité de l'air est bonne. Aucune mesure à prendre.",
        "advice_moderate": "Les personnes particulièrement sensibles devraient envisager de réduire les efforts "
        "prolongés ou intenses à l'extérieur.",
        "advice_unhealthy_sensitive": "Les personnes atteintes d'une maladie cardiaque ou pulmonaire, les personnes "
        "âgées, les enfants et les personnes enceintes devraient limiter le temps passé et les efforts intenses à "
        "l'extérieur. Envisagez de fermer les fenêtres et de faire fonctionner un purificateur d'air.",
        "advice_unhealthy": "Tout le monde devrait réduire les efforts à l'extérieur, et les personnes sensibles "
        "devraient les éviter. Gardez les fenêtres fermées et faites fonctionner un purificateur d'air ou réglez la "
        "ventilation en recirculation.",
        "advice_very_unhealthy": "Tout le monde devrait éviter les efforts prolongés à l'extérieur, et les personnes "
        "sensibles devraient rester à l'intérieur. Gardez les fenêtres fermées, filtrez l'air intérieur et portez un "
        "masque N95 à l'extérieur.",
        "advice_hazardous": "Tout le monde devrait rester à l'intérieur, fenêtres fermées, avec de l'air filtré. "
        "Portez un masque N95 si vous devez sortir.",
        "advice_low_risk": "Qualité de l'air idéale pour les activités à l'extérieur.",
        "advice_moderate_risk": "Les personnes à risque devraient envisager de réduire ou de reporter les activités "
        "intenses à l'extérieur si elles ont des symptômes. Les autres n'ont pas à modifier leurs activités, à moins "
        "d'avoir des symptômes.",
        "advice_high_risk": "Les personnes à risque devraient réduire ou reporter les activités intenses à "
        "l'extérieur, et les enfants et les personnes âgées devraient se ménager. Tout le monde devrait ralentir en "
        "cas de symptômes. Gardez les fenêtres fermées et filtrez l'air intérieur.",
        "advice_very_high_risk": "Les personnes à risque, les enfants et les personnes âgées devraient éviter les "
        "activités intenses à l'extérieur, et tout le monde devrait les réduire ou les reporter, surtout en cas de "
        "symptômes comme la toux ou une irritation de la gorge. Restez à l'intérieur avec de l'air filtré.",
        "advice_none": "Aucun incendie signalé n'est assez proche pour être préoccupant ici.",
        "advice_watch": "Il y a des incendies dans la région. Restez informé et révisez votre plan d'évacuation.",
        "advice_warning": "Un incendie est proche. Soyez prêt à partir : préparez l'essentiel, gardez le plein de "
        "votre véhicule et suivez les consignes des autorités locales.",
        "advice_danger": "Un incendie est très proche. Suivez les consignes des autorités locales et soyez prêt à "
        "partir immédiatement.",
        "smoke_worst_now": "Les PM2,5 sont à leur maximum en ce moment, à {pm25} µg/m³",
        "smoke_peak": "Les PM2,5 atteindront un maximum de {pm25} µg/m³ {when}",
        "smoke_now_only": "Les PM2,5 sont à {pm25} µg/m³ en ce moment",
        "today_at": "aujourd'hui à {time}",
        "tomorrow_at": "demain à {time}",
        "reason_fire": "Incendie {fire} ({stage}), à {distance} {direction}",
        "reason_perimeter": "Périmètre d'incendie à {distance}",
        "reason_hotspot": "Point chaud détecté par satellite à {distance} (peut-être un incendie non signalé)",
        "reason_fire_nearby": "1 incendie actif dans le rayon d'alerte : {fire}, à {distance} {direction}",
        "reason_fires_nearby": "{count} incendies actifs dans le rayon d'alerte, le plus proche étant {fire}, à "
        "{distance} {direction}",
        "reason_hotspot_nearby": "1 point chaud détecté par satellite dans le rayon d'alerte",
        "reason_hotspots_nearby": "{count} points chauds détectés par satellite dans le rayon d'alerte",
        "reason_fire_danger": "Danger d'incendie : {danger}",
        "reason_none": "Aucun incendie actif ni point chaud dans le rayon d'alerte",
        "place": "incendie {fire}, à {distance} {direction} ({zone})",
        "zone_home": "Maison",
        "alert_new_fire_nearby": "Nouvel {place} : {stage}",
        "alert_new_fire_nearby_size": "Nouvel {place} : {stage}, {size}",
        "alert_stage_changed": "Maintenant {stage} : {place}",
        "alert_fire_grew": "Passé de {previous_size} à {size} : {place}",
        "alert_fire_out": "Déclaré éteint : {place}",
        "stage_OC": "hors contrôle",
        "stage_BH": "contenu",
        "stage_UC": "maîtrisé",
        "stage_unknown": "actif",
        "danger_Low": "Bas",
        "danger_Moderate": "Modéré",
        "danger_High": "Élevé",
        "danger_Very high": "Très élevé",
        "danger_Extreme": "Extrême",
    },
}


def text_language(setting: str, home_assistant_language: str) -> str:
    """The language for CWFIS's sentences: the one picked under Configure, or Home Assistant's own when automatic.

    Any language CWFIS has no text for gets English, as Home Assistant's own translations do.
    """
    language = home_assistant_language if setting == DEFAULT_LANGUAGE else setting
    language = language.split("-")[0]  # "en-GB" is English
    return language if language in TEXTS else "en"


def fire_label(fire_id: str) -> str:
    """A fire's ID without the year, as its map marker is named: '2026_BC_2026_K71668' -> 'BC K71668'."""
    year, _, rest = fire_id.partition("_")
    return (rest.replace(f"_{year}_", "_") if rest else year).replace("_", " ")


@dataclass(frozen=True)
class Wording:
    """How to say things to this user: the language, miles or kilometres, and a 12- or 24-hour clock."""

    language: str
    miles: bool = False
    twelve_hour: bool = False

    def text(self, key: str, **values: Any) -> str:
        """The sentence `key` in this language, with its placeholders filled in."""
        return TEXTS[self.language][key].format(**values)

    def _number(self, value: float) -> str:
        """A number as people write it: one decimal below 10, whole above, thousands separated ("1,200", "1 200")."""
        shown = f"{value:.1f}".removesuffix(".0") if value < 9.95 else f"{value:,.0f}"
        if self.language == "fr":  # decimal comma, and a no-break space between thousands
            shown = shown.replace(",", "\u00a0").replace(".", ",")
        return shown

    def distance(self, km: float) -> str:
        """A distance in the unit Home Assistant uses: "26 mi" or "42 km"."""
        if self.miles:
            miles = DistanceConverter.convert(km, UnitOfLength.KILOMETERS, UnitOfLength.MILES)
            return f"{self._number(miles)} mi"
        return f"{self._number(km)} km"

    def size(self, hectares: float) -> str:
        """A fire's size in hectares, as the agencies report it, with acres added for people who use miles."""
        shown = f"{self._number(hectares)} ha"
        if self.miles:
            shown += f" ({self._number(hectares * ACRES_PER_HECTARE)} acres)"
        return shown

    def direction(self, degrees: float) -> str:
        """A 16-point compass direction, e.g. 'NNW' (French writes west as O: 'NNO')."""
        point = COMPASS[round(degrees / 22.5) % 16]
        return point.replace("W", "O") if self.language == "fr" else point

    def stage(self, code: str | None) -> str:
        """A stage of control in words; a code CWFIS doesn't know is shown as it is."""
        if not code:
            return self.text("stage_unknown")
        return TEXTS[self.language].get(f"stage_{code}", code)

    def when(self, moment: datetime) -> str:
        """A time today or tomorrow, on Home Assistant's clock: "tomorrow at 3 PM", "demain à 15 h"."""
        moment = dt_util.as_local(moment)
        if self.language == "fr":
            clock = f"{moment.hour} h" + (f" {moment.minute:02}" if moment.minute else "")
        elif self.twelve_hour:
            minutes = f":{moment.minute:02}" if moment.minute else ""
            clock = f"{moment.hour % 12 or 12}{minutes} {'AM' if moment.hour < 12 else 'PM'}"
        else:
            clock = f"{moment:%H:%M}"
        today = dt_util.now().date()
        return self.text("tomorrow_at" if moment.date() == today + timedelta(days=1) else "today_at", time=clock)

    def smoke_summary(self, now: float | None, peak: float | None, peak_time: datetime | None) -> str | None:
        """When the smoke is at its worst over the next 24 hours, or None when there's nothing to go on."""
        if peak is None or peak_time is None:
            return None if now is None else self.text("smoke_now_only", pm25=self._number(now))
        # The forecast's peak can be the hour that's already under way.
        if peak_time <= dt_util.utcnow() or (now is not None and now >= peak):
            return self.text("smoke_worst_now", pm25=self._number(max(peak, now or 0)))
        return self.text("smoke_peak", pm25=self._number(peak), when=self.when(peak_time))

    def fire_alert(self, event_type: str, zone: str, fire: dict[str, Any], previous_size: float | None = None) -> str:
        """One line for a Fire alert event, ready for a notification: what happened, to which fire, and where."""
        place = self.text(
            "place",
            fire=fire_label(fire["national_fire_id"]),
            distance=self.distance(fire["distance"]),
            direction=self.direction(fire["bearing"]),
            zone=self.text("zone_home") if zone == "Home" else zone,
        )
        size = fire.get("fire_size")
        key = f"alert_{event_type}"
        if event_type == "new_fire_nearby" and size:
            key += "_size"
        return self.text(
            key,
            place=place,
            stage=self.stage(fire.get("stage_of_control_status")),
            size=self.size(size or 0),
            previous_size=self.size(previous_size or 0),
        )


def wording(hass: HomeAssistant, language_setting: str) -> Wording:
    """The wording for this Home Assistant's language, units and country, right now (they can change while it runs)."""
    return Wording(
        language=text_language(language_setting, hass.config.language),
        miles=hass.config.units.length_unit == UnitOfLength.MILES,
        twelve_hour=hass.config.country in TWELVE_HOUR_COUNTRIES,
    )
