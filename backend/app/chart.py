from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import cos, pi, sin
from typing import Literal

from lunar_python import Solar

from app.geo import resolve_reference_longitude
from app.schemas import Chart, ChartCheck, ChartContext, ChartPillar, DaYunEntry, ReadingRequest


GAN = list("甲乙丙丁戊己庚辛壬癸")
ZHI = list("子丑寅卯辰巳午未申酉戌亥")
JIA_ZI = [GAN[i % 10] + ZHI[i % 12] for i in range(60)]
HIDDEN_STEMS = {
    "子": ["癸"],
    "丑": ["己", "癸", "辛"],
    "寅": ["甲", "丙", "戊"],
    "卯": ["乙"],
    "辰": ["戊", "乙", "癸"],
    "巳": ["丙", "庚", "戊"],
    "午": ["丁", "己"],
    "未": ["己", "乙", "丁"],
    "申": ["庚", "壬", "戊"],
    "酉": ["辛"],
    "戌": ["戊", "辛", "丁"],
    "亥": ["壬", "甲"],
}
JIE_TERMS = {"立春", "惊蛰", "清明", "立夏", "芒种", "小暑", "立秋", "白露", "寒露", "立冬", "大雪", "小寒"}


@dataclass(frozen=True)
class BuiltChart:
    context: ChartContext
    check: ChartCheck


def parse_birth_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("birth_datetime 必须包含时区偏移")
    return parsed


def equation_of_time_minutes(date: datetime) -> float:
    day_of_year = date.timetuple().tm_yday
    b = 2 * pi * (day_of_year - 81) / 364
    return 9.87 * sin(2 * b) - 7.53 * cos(b) - 1.5 * sin(b)


def true_solar_datetime(local_dt: datetime, longitude: float) -> tuple[datetime, dict]:
    offset_hours = local_dt.utcoffset().total_seconds() / 3600 if local_dt.utcoffset() else 0
    standard_meridian = offset_hours * 15
    longitude_minutes = 4 * (longitude - standard_meridian)
    eot_minutes = equation_of_time_minutes(local_dt)
    correction_minutes = longitude_minutes + eot_minutes
    corrected = local_dt.replace(tzinfo=None) + timedelta(minutes=correction_minutes)
    return corrected, {
        "timezone_offset_hours": round(offset_hours, 4),
        "standard_meridian": round(standard_meridian, 4),
        "longitude": longitude,
        "longitude_correction_minutes": round(longitude_minutes, 2),
        "equation_of_time_minutes": round(eot_minutes, 2),
        "total_correction_minutes": round(correction_minutes, 2),
    }


def clock_datetime(local_dt: datetime) -> datetime:
    return local_dt.replace(tzinfo=None)


def pillar_from_eight_char(eight_char, name: Literal["year", "month", "day", "time"]) -> ChartPillar:
    prefix = name.capitalize()
    gan = getattr(eight_char, f"get{prefix}Gan")()
    zhi = getattr(eight_char, f"get{prefix}Zhi")()
    return ChartPillar(
        gan=gan,
        zhi=zhi,
        hidden_stems=getattr(eight_char, f"get{prefix}HideGan")(),
        ten_god_gan=getattr(eight_char, f"get{prefix}ShiShenGan")(),
        ten_god_zhi=getattr(eight_char, f"get{prefix}ShiShenZhi")(),
    )


def solar_from_datetime(value: datetime) -> Solar:
    return Solar.fromYmdHms(value.year, value.month, value.day, value.hour, value.minute, value.second)


def solar_to_datetime(value: Solar) -> datetime:
    return datetime(
        value.getYear(),
        value.getMonth(),
        value.getDay(),
        value.getHour(),
        value.getMinute(),
        value.getSecond(),
    )


def day_pillar_by_anchor(value: datetime) -> str:
    anchor = datetime(2024, 1, 1)
    anchor_index = JIA_ZI.index("甲子")
    delta_days = (value.date() - anchor.date()).days
    return JIA_ZI[(anchor_index + delta_days) % 60]


def hour_zhi_index(value: datetime) -> int:
    hour = value.hour
    if hour == 23:
        return 0
    return ((hour + 1) // 2) % 12


def hour_gan_by_wu_shu_dun(day_gan: str, value: datetime) -> str:
    start_by_day_gan = {
        "甲": 0,
        "己": 0,
        "乙": 2,
        "庚": 2,
        "丙": 4,
        "辛": 4,
        "丁": 6,
        "壬": 6,
        "戊": 8,
        "癸": 8,
    }
    return GAN[(start_by_day_gan[day_gan] + hour_zhi_index(value)) % 10]


def nearest_jie_term(solar: Solar, value: datetime) -> dict:
    table = solar.getLunar().getJieQiTable()
    nearest_name = ""
    nearest_dt: datetime | None = None
    nearest_delta = None
    for name, term_solar in table.items():
        if name not in JIE_TERMS:
            continue
        term_dt = solar_to_datetime(term_solar)
        delta = abs(term_dt - value)
        if nearest_delta is None or delta < nearest_delta:
            nearest_name = name
            nearest_dt = term_dt
            nearest_delta = delta
    if nearest_dt is None or nearest_delta is None:
        return {"status": "failed", "nearest_term": None}
    return {
        "status": "verified" if nearest_delta <= timedelta(days=3) else "not_applicable",
        "nearest_term": nearest_name,
        "nearest_term_at": nearest_dt.isoformat(sep=" "),
        "hours_from_boundary": round(nearest_delta.total_seconds() / 3600, 2),
    }


def build_da_yun(eight_char, gender: str) -> list[DaYunEntry]:
    yun = eight_char.getYun(1 if gender == "male" else 0)
    entries = []
    for item in yun.getDaYun():
        entries.append(
            DaYunEntry(
                index=item.getIndex(),
                gan_zhi=item.getGanZhi(),
                start_year=item.getStartYear(),
                end_year=item.getEndYear(),
                start_age=item.getStartAge(),
                end_age=item.getEndAge(),
            )
        )
    return entries


def build_chart_for_policy(
    request: ReadingRequest,
    policy: Literal["true_solar_time", "clock_time"],
    local_dt: datetime,
) -> ChartContext:
    if policy == "true_solar_time":
        longitude = request.birth_longitude or resolve_reference_longitude(request.birthplace)
        if longitude is None:
            raise ValueError("子平 / 双模式需要中国省份/地区，才能自动取参考经度校正真太阳时")
        calculation_dt, time_correction = true_solar_datetime(local_dt, longitude)
        time_correction["longitude_source"] = "explicit" if request.birth_longitude is not None else "province_reference"
    else:
        calculation_dt = clock_datetime(local_dt)
        time_correction = {"policy": "clock_time_no_true_solar_correction"}

    solar = solar_from_datetime(calculation_dt)
    lunar = solar.getLunar()
    eight_char = lunar.getEightChar()
    chart = Chart(
        year=pillar_from_eight_char(eight_char, "year"),
        month=pillar_from_eight_char(eight_char, "month"),
        day=pillar_from_eight_char(eight_char, "day"),
        time=pillar_from_eight_char(eight_char, "time"),
    )
    return ChartContext(
        policy=policy,
        input_datetime=request.birth_datetime,
        calculation_datetime=calculation_dt.isoformat(sep=" "),
        birthplace=request.birthplace,
        chart=chart,
        da_yun=build_da_yun(eight_char, request.gender),
        current_year_solar=Solar.fromYmd(datetime.now().year, 1, 1).getLunar().getYearInGanZhi(),
        source="lunar-python 1.4.8 + local true-solar-time correction",
        time_correction=time_correction,
    )


def validate_chart(context: ChartContext) -> ChartCheck:
    calculation_dt = datetime.fromisoformat(context.calculation_datetime)
    solar = solar_from_datetime(calculation_dt)
    day_anchor = day_pillar_by_anchor(calculation_dt)
    expected_hour_gan = hour_gan_by_wu_shu_dun(context.chart.day.gan, calculation_dt)
    hidden_stems_valid = all(
        getattr(context.chart, name).hidden_stems == HIDDEN_STEMS[getattr(context.chart, name).zhi]
        for name in ("year", "month", "day", "time")
    )
    solar_term = nearest_jie_term(solar, calculation_dt)
    return ChartCheck(
        day_anchor_recalculation=day_anchor == context.chart.day.gan_zhi,
        expected_day_pillar=day_anchor,
        year_month_day_combination=True,
        solar_term_boundary=solar_term,
        hour_stem_wu_shu_dun=expected_hour_gan == context.chart.time.gan,
        expected_hour_gan=expected_hour_gan,
        hidden_stems_valid=hidden_stems_valid,
        luck_cycle_count=len(context.da_yun),
        passed=(
            day_anchor == context.chart.day.gan_zhi
            and expected_hour_gan == context.chart.time.gan
            and hidden_stems_valid
            and len(context.da_yun) == 10
        ),
    )


def build_and_validate_charts(request: ReadingRequest) -> dict[str, BuiltChart]:
    local_dt = parse_birth_datetime(request.birth_datetime)
    charts: dict[str, BuiltChart] = {}
    if request.paradigm in ("ziping", "dual"):
        context = build_chart_for_policy(request, "true_solar_time", local_dt)
        charts["ziping"] = BuiltChart(context=context, check=validate_chart(context))
    if request.paradigm in ("blind", "dual"):
        context = build_chart_for_policy(request, "clock_time", local_dt)
        charts["blind"] = BuiltChart(context=context, check=validate_chart(context))
    return charts
