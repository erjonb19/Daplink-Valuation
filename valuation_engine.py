"""
valuation_engine.py
-------------------
All valuation math lives here. No Streamlit imports — pure Python so it can
be tested independently or swapped into a different frontend later.

THREE VALUATION METHODS (matching the Daplink Opinion of Value report):
  1. Revenue Multiple      — 65%-85% of trailing 3-year weighted avg revenue
  2. SDE Multiple          — SDE × multiple (typically 1.5x–2.5x for dental)
  3. Capitalization Rate   — Normalized earnings / cap rate (typically 20%)

BLENDED VALUE = weighted average of the three methods.

SDE (Seller's Discretionary Earnings) FORMULA (consensus from SDE_Alg.docx):
  SDE = Net Income
        + Owner Salary (add back — new owner sets their own comp)
        - Market Rate  (subtract fair market dentist salary for the area)
        + Depreciation & Amortization (non-cash)
        + Interest     (new owner refinances)
        + Owner Perks  (auto, health insurance excess, travel, meals, gifts)
        + Non-Recurring Items (one-time expenses that won't repeat)

EXPENSE LINE ITEMS come from DAP Mapping.xlsx — 28 categories mapped to
IRS Form 1120S and 1065 field numbers so the RAG layer can auto-populate them.

HOW TO TEST THIS FILE STANDALONE:
  python valuation_engine.py
  → runs the built-in demo using Roselle Dental Center 2021 actuals
  → prints SDE, all three valuations, and blended value to console
"""

from dataclasses import dataclass, field
from typing import Optional
import json


# ---------------------------------------------------------------------------
# Industry benchmark constants (sourced from Daplink Opinion of Value report)
# ---------------------------------------------------------------------------

INDUSTRY_BENCHMARKS = {
    "staff_salaries_pct":      (0.25, 0.30),   # 25–30% of revenue
    "occupancy_pct":           (0.06, 0.10),   # 6–10% of revenue
    "dental_supplies_pct":     (0.05, 0.08),   # 5–8%
    "lab_fees_pct":            (0.05, 0.10),   # 5–10%
    "advertising_pct":         (0.02, 0.05),   # 2–5%
    "office_supplies_pct":     (0.01, 0.02),   # 1–2%
    "hygiene_production_pct":  (0.20, 0.30),   # 20–30% of total production
    "profitability_pct":       (0.30, 0.40),   # 30–40% pre-doctor-comp
    "collection_rate":         (0.95, 1.00),   # 95–100%
    "over_90_day_ar_pct":      (0.00, 0.15),   # <15% of total AR is healthy
}

# Market rate for owner-dentist compensation by location tier
MARKET_RATE_BY_LOCATION = {
    "rural":    150_000,
    "suburban": 175_000,
    "urban":    200_000,
}

# Revenue multiple range used in Method 1
REVENUE_MULTIPLE_LOW  = 0.65
REVENUE_MULTIPLE_HIGH = 0.85

# SDE multiple range used in Method 2 (dental practices)
SDE_MULTIPLE_LOW  = 1.5
SDE_MULTIPLE_HIGH = 2.5
SDE_MULTIPLE_MID  = 2.0   # default when no comparables provided

# Capitalization rate used in Method 3
CAP_RATE = 0.20   # 20% — standard for dental (Professional Practice Consultants)

# Weighted average weights for the three years (most recent = heaviest)
YEAR_WEIGHTS = {1: 1, 2: 2, 3: 3}   # year1=oldest, year3=most recent


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class YearFinancials:
    """
    One year of practice financials.

    All fields map directly to DAP Mapping.xlsx expense categories
    (which in turn map to IRS Form 1120S / 1065 line numbers).

    TESTING: instantiate with actual numbers from a P&L or tax return.
    Set any field to 0 if the practice doesn't have that expense.
    """
    year: int                              # e.g. 2021

    # Revenue
    gross_revenue: float = 0.0
    patient_refunds: float = 0.0          # subtracted to get net revenue

    # Expense line items (from DAP Mapping — 1120S/1065 field names in comments)
    advertising: float = 0.0             # 1120S line 16
    bank_charges: float = 0.0            # 1120S line 20 (other deductions)
    business_licenses: float = 0.0       # 1120S line 20
    compensation_of_officers: float = 0.0  # 1120S line 7 — owner salary
    computer_expenses: float = 0.0       # 1120S line 20
    continuing_education: float = 0.0    # 1120S line 20
    dental_supplies: float = 0.0         # 1120S line 20
    depreciation: float = 0.0            # 1120S line 14
    amortization: float = 0.0            # 1120S line 20
    dues_subscriptions: float = 0.0      # 1120S line 20
    employee_procurement: float = 0.0    # 1120S line 20
    gifts_flowers: float = 0.0           # 1120S line 20
    insurance: float = 0.0               # 1120S line 20
    interest: float = 0.0                # 1120S line 13
    lab_fees: float = 0.0                # 1120S line 20
    meals_entertainment: float = 0.0     # 1120S line 20
    medical_waste: float = 0.0           # 1120S line 20
    miscellaneous: float = 0.0           # 1120S line 20
    office_supplies: float = 0.0         # 1120S line 20
    pension_profit_sharing: float = 0.0  # 1120S line 17
    postage: float = 0.0                 # 1120S line 20
    printing: float = 0.0                # 1120S line 20
    professional_fees: float = 0.0       # 1120S line 20
    rents: float = 0.0                   # 1120S line 11
    repairs_maintenance: float = 0.0     # 1120S line 9
    salaries_wages: float = 0.0          # 1120S line 8 (staff only, not owner)
    taxes_licenses: float = 0.0          # 1120S line 12
    telephone: float = 0.0               # 1120S line 20
    uniforms: float = 0.0                # 1120S line 20
    associate_fees: float = 0.0          # outside services / contracted docs
    utilities: float = 0.0               # 1120S line 20
    auto_expense: float = 0.0            # 1120S line 20 — often personal
    travel: float = 0.0                  # 1120S line 20 — often personal
    marketing_promotion: float = 0.0     # 1120S line 20

    # Reported net income (from tax return line 22 / P&L bottom line)
    reported_net_income: float = 0.0

    @property
    def net_revenue(self) -> float:
        return self.gross_revenue - self.patient_refunds

    @property
    def total_expenses(self) -> float:
        return (
            self.advertising + self.bank_charges + self.business_licenses +
            self.compensation_of_officers + self.computer_expenses +
            self.continuing_education + self.dental_supplies +
            self.depreciation + self.amortization + self.dues_subscriptions +
            self.employee_procurement + self.gifts_flowers + self.insurance +
            self.interest + self.lab_fees + self.meals_entertainment +
            self.medical_waste + self.miscellaneous + self.office_supplies +
            self.pension_profit_sharing + self.postage + self.printing +
            self.professional_fees + self.rents + self.repairs_maintenance +
            self.salaries_wages + self.taxes_licenses + self.telephone +
            self.uniforms + self.associate_fees + self.utilities +
            self.auto_expense + self.travel + self.marketing_promotion
        )


@dataclass
class PracticeProfile:
    """
    Non-financial practice attributes used in the 7-factor valuation model
    (matching sections 3–7 of the Daplink Opinion of Value report).

    TESTING: these qualitative fields adjust the revenue multiple up or down
    within the 65%–85% range. Strong profile → closer to 85%.
    """
    practice_name: str = "Practice"
    location_type: str = "suburban"       # "rural", "suburban", "urban"
    specialty: str = "General Dentistry"
    active_patients: int = 0              # 24-month count
    new_patients_per_month: int = 0
    patient_mix_ffs_pct: float = 0.0      # 0–1.0 (fee-for-service %)
    patient_mix_ppo_pct: float = 0.0
    patient_mix_medicaid_pct: float = 0.0
    hygiene_production: float = 0.0       # dollar amount
    total_production: float = 0.0
    total_operatories: int = 0
    equipped_operatories: int = 0
    has_digital_xray: bool = False
    has_cbct: bool = False
    has_cadcam: bool = False
    has_intraoral_camera: bool = False
    building_owned: bool = False
    lease_expiration_years: float = 0.0   # years remaining on lease
    monthly_rent: float = 0.0
    total_ar: float = 0.0
    over_90_day_ar: float = 0.0
    total_adjustments: float = 0.0

    @property
    def hygiene_pct(self) -> float:
        if self.total_production == 0:
            return 0.0
        return self.hygiene_production / self.total_production

    @property
    def collection_rate(self) -> float:
        if self.total_production == 0:
            return 0.0
        # collections approximated as total_production - adjustments
        collections = self.total_production - self.total_adjustments
        return collections / self.total_production

    @property
    def over_90_pct(self) -> float:
        if self.total_ar == 0:
            return 0.0
        return self.over_90_day_ar / self.total_ar


@dataclass
class SDEAdjustment:
    """One add-back (or add-forward) line in the SDE worksheet."""
    label: str
    amount: float
    direction: str   # "add" or "subtract"
    explanation: str = ""

    @property
    def signed_amount(self) -> float:
        return self.amount if self.direction == "add" else -self.amount


@dataclass
class ValuationResult:
    """Full output of the valuation engine — everything needed to render the report."""
    practice_name: str
    # Per-year SDE
    year_results: list        # list of dicts with per-year detail
    weighted_avg_revenue: float
    weighted_avg_sde: float
    market_rate_used: float
    # Three method outputs
    method1_revenue_low: float
    method1_revenue_high: float
    method1_revenue_mid: float
    method2_sde_low: float
    method2_sde_high: float
    method2_sde_mid: float
    method3_cap_rate_value: float
    # Blended
    blended_value: float
    # Benchmarks
    benchmark_flags: list     # list of dicts with benchmark comparisons
    # Growth opportunities
    growth_opportunities: list
    # EBITDA and DSC
    ebitda: float
    dsc_ratio: float


# ---------------------------------------------------------------------------
# Core engine functions
# ---------------------------------------------------------------------------

def compute_sde(
    year: YearFinancials,
    market_rate: float,
    owner_insurance_addback: float = 0.0,
) -> tuple[float, list[SDEAdjustment]]:
    """
    Compute SDE for a single year using the consensus formula from SDE_Alg.docx.

    Returns (sde_value, list_of_adjustments) so the UI can show the worksheet.

    ADD-BACKS applied:
      + compensation_of_officers   (owner took salary — add it all back)
      - market_rate                (subtract fair dentist market comp)
      + depreciation               (non-cash)
      + amortization               (non-cash)
      + interest                   (new owner refinances)
      + gifts_flowers              (discretionary / personal)
      + auto_expense * 0.85        (85% assumed personal — per Daniel's note)
      + travel                     (discretionary)
      + meals_entertainment        (discretionary)
      + continuing_education - 2500  (standardize to $2,500/doctor)
      + insurance addback          (personal insurance run through practice)
      + pension/profit-sharing     (owner + family — new owner decides)
      + associate_fees             (absorbed post-sale if staff covers)
      + non-recurring items        (passed in as owner_insurance_addback for now)

    HOW TO TEST:
      Call with a YearFinancials object and a market_rate float.
      Print the returned list of SDEAdjustment to see each line.
    """
    adjustments: list[SDEAdjustment] = []
    base = year.reported_net_income

    # Add back owner salary
    if year.compensation_of_officers > 0:
        adjustments.append(SDEAdjustment(
            label="Owner Compensation Add-back",
            amount=year.compensation_of_officers,
            direction="add",
            explanation="Owner salary removed — new owner sets their own comp."
        ))

    # Subtract market rate
    adjustments.append(SDEAdjustment(
        label="Market Rate Dentist Salary",
        amount=market_rate,
        direction="subtract",
        explanation=f"Fair market compensation for a dentist-owner in this area: ${market_rate:,.0f}."
    ))

    # Non-cash: depreciation
    if year.depreciation > 0:
        adjustments.append(SDEAdjustment(
            label="Depreciation Add-back",
            amount=year.depreciation,
            direction="add",
            explanation="Non-cash accounting charge — added back per standard SDE methodology."
        ))

    # Non-cash: amortization
    if year.amortization > 0:
        adjustments.append(SDEAdjustment(
            label="Amortization Add-back",
            amount=year.amortization,
            direction="add",
            explanation="Non-cash accounting charge — added back per standard SDE methodology."
        ))

    # Interest (new owner refinances)
    if year.interest > 0:
        adjustments.append(SDEAdjustment(
            label="Interest Add-back",
            amount=year.interest,
            direction="add",
            explanation="Loan interest — new owner can refinance at current rates."
        ))

    # Discretionary: gifts
    if year.gifts_flowers > 0:
        adjustments.append(SDEAdjustment(
            label="Gifts & Flowers Add-back",
            amount=year.gifts_flowers,
            direction="add",
            explanation="Discretionary owner expense — excluded from normalized overhead."
        ))

    # Auto: 85% assumed personal (per Daniel's SDE note)
    if year.auto_expense > 0:
        auto_addback = year.auto_expense * 0.85
        adjustments.append(SDEAdjustment(
            label="Auto Expense Add-back (85%)",
            amount=auto_addback,
            direction="add",
            explanation="$15K+ auto expense well above market rate — 85% assumed personal use."
        ))

    # Travel: 100% discretionary
    if year.travel > 0:
        adjustments.append(SDEAdjustment(
            label="Travel Add-back",
            amount=year.travel,
            direction="add",
            explanation="Discretionary owner expense — excluded from normalized overhead."
        ))

    # Meals & entertainment
    if year.meals_entertainment > 0:
        adjustments.append(SDEAdjustment(
            label="Meals & Entertainment Add-back",
            amount=year.meals_entertainment,
            direction="add",
            explanation="Discretionary owner expense."
        ))

    # Continuing education: normalize to $2,500/doctor
    std_ce = 2_500.0
    if year.continuing_education > std_ce:
        ce_addback = year.continuing_education - std_ce
        adjustments.append(SDEAdjustment(
            label="Continuing Education (normalize to $2,500)",
            amount=ce_addback,
            direction="add",
            explanation=f"CE standardized to ${std_ce:,.0f}/doctor. Excess added back."
        ))

    # Personal insurance (passed in explicitly)
    if owner_insurance_addback > 0:
        adjustments.append(SDEAdjustment(
            label="Personal Insurance Add-back",
            amount=owner_insurance_addback,
            direction="add",
            explanation="Personal health/disability/auto insurance run through practice."
        ))

    # Pension / profit-sharing (owner + family)
    if year.pension_profit_sharing > 0:
        adjustments.append(SDEAdjustment(
            label="Pension & Profit Sharing Add-back",
            amount=year.pension_profit_sharing,
            direction="add",
            explanation="Owner/family profit sharing — new owner decides their own plan."
        ))

    # Associate fees (if staff can absorb post-sale)
    if year.associate_fees > 0:
        adjustments.append(SDEAdjustment(
            label="Associate Fees Add-back",
            amount=year.associate_fees,
            direction="add",
            explanation="Contracted associate production — absorbed by incoming owner."
        ))

    total_addbacks = sum(a.signed_amount for a in adjustments)
    sde = base + total_addbacks
    return sde, adjustments


def weighted_average(values: list[float], weights: list[float]) -> float:
    """Simple weighted average. Weights don't need to sum to 1."""
    total_weight = sum(weights)
    if total_weight == 0:
        return 0.0
    return sum(v * w for v, w in zip(values, weights)) / total_weight


def score_practice_profile(profile: PracticeProfile) -> float:
    """
    Score 0.0–1.0 based on qualitative practice attributes.
    Used to position the revenue multiple within the 65%–85% range.

    Score 1.0 → use 85% multiple (premium practice)
    Score 0.0 → use 65% multiple (distressed / below-average)

    HOW TO TEST:
      Build a PracticeProfile, call this function, expect a float 0–1.
      A 100% FFS practice with 1,500 active patients and digital tech → ~0.85+
    """
    score = 0.0
    max_score = 0.0

    def add(pts, earned):
        nonlocal score, max_score
        max_score += pts
        score += earned

    # Patient mix — FFS is premium, Medicaid is a discount
    add(20, profile.patient_mix_ffs_pct * 20)
    add(10, profile.patient_mix_ppo_pct * 10)
    add(10, max(0, 10 - profile.patient_mix_medicaid_pct * 20))

    # Active patient count (FFS healthy = 900–1200, PPO = 1500+)
    if profile.active_patients >= 1500:
        add(10, 10)
    elif profile.active_patients >= 900:
        add(10, 7)
    elif profile.active_patients >= 600:
        add(10, 4)
    else:
        add(10, 0)

    # Hygiene production % (benchmark 25%)
    hyg = profile.hygiene_pct
    if 0.20 <= hyg <= 0.30:
        add(10, 10)
    elif 0.15 <= hyg < 0.20 or 0.30 < hyg <= 0.35:
        add(10, 6)
    else:
        add(10, 2)

    # Technology
    tech_score = sum([
        profile.has_digital_xray * 4,
        profile.has_cbct * 3,
        profile.has_cadcam * 2,
        profile.has_intraoral_camera * 1,
    ])
    add(10, min(10, tech_score))

    # Operatories (5+ is preferred)
    if profile.total_operatories >= 5:
        add(10, 10)
    elif profile.total_operatories >= 3:
        add(10, 6)
    else:
        add(10, 2)

    # Lease stability (>3 years remaining = stable)
    if profile.building_owned:
        add(10, 10)
    elif profile.lease_expiration_years >= 3:
        add(10, 8)
    elif profile.lease_expiration_years >= 1:
        add(10, 4)
    else:
        add(10, 0)

    # AR health
    if profile.over_90_pct <= 0.10:
        add(10, 10)
    elif profile.over_90_pct <= 0.20:
        add(10, 6)
    else:
        add(10, 0)

    return score / max_score if max_score > 0 else 0.5


def identify_growth_opportunities(
    profile: PracticeProfile,
    year_data: list[YearFinancials],
) -> list[dict]:
    """
    Return a list of flagged growth opportunities matching the 10 standard
    categories from the Daplink Opinion of Value report (page 21).

    Each item: {"opportunity": str, "flagged": bool, "reason": str}

    HOW TO TEST:
      Pass a profile with low hygiene % → expect "Hygiene recall system" flagged.
      Pass a profile with advertising < 2% → expect "External marketing" flagged.
    """
    ops = []
    latest = year_data[-1] if year_data else None
    rev = latest.net_revenue if latest else 1

    def flag(name, condition, reason):
        ops.append({"opportunity": name, "flagged": condition, "reason": reason})

    flag(
        "Expand Operating Hours / Doctor Schedule",
        profile.new_patients_per_month < 20,
        "New patient flow below 20/month suggests schedule capacity available."
    )
    flag(
        "Implement / Enhance Internal Marketing Plan",
        profile.new_patients_per_month < 15,
        "Low new patient flow — internal referral program likely underutilized."
    )
    flag(
        "Retain Specialty Services In-House",
        latest.associate_fees / rev > 0.03 if latest and rev > 0 else False,
        "Associate/specialist fees exceed 3% of revenue — retaining in-house could improve margins."
    )
    flag(
        "Utilize Patient Communication System",
        profile.over_90_pct > 0.15,
        "AR over 90 days is elevated — automated reminders could improve collections."
    )
    flag(
        "Establish / Upgrade Website",
        profile.new_patients_per_month < 10,
        "Very low new patient flow — digital presence likely needs investment."
    )
    flag(
        "Upgrade Technology / Diagnostic Equipment",
        not profile.has_digital_xray or not profile.has_cbct,
        "Missing key diagnostic technology that increases case acceptance."
    )
    flag(
        "Equip Additional Operatories",
        profile.total_operatories > profile.equipped_operatories,
        f"{profile.total_operatories - profile.equipped_operatories} unequipped operatory/ies — low-cost capacity expansion."
    )
    flag(
        "Implement / Enhance External Marketing Plan",
        latest.advertising / rev < 0.02 if latest and rev > 0 else False,
        "Advertising below 2% of revenue — below industry benchmark of 2–5%."
    )
    flag(
        "Decrease Overhead Expenses",
        latest.total_expenses / rev > 0.65 if latest and rev > 0 else False,
        "Total overhead above 65% of revenue — review staffing and supply costs."
    )
    flag(
        "Enhance Online Reputation",
        profile.new_patients_per_month < 12,
        "Low new patient flow often correlates with limited online review presence."
    )
    return ops


def compute_benchmarks(
    profile: PracticeProfile,
    year_data: list[YearFinancials],
) -> list[dict]:
    """
    Compare key expense categories against industry benchmarks.
    Returns list of dicts: {category, actual_pct, benchmark_low, benchmark_high, status}
    status: "good" | "watch" | "high"

    HOW TO TEST:
      Build a practice where dental_supplies = 10% of revenue.
      Expect status="high" since benchmark is 5–8%.
    """
    latest = year_data[-1] if year_data else None
    if not latest or latest.net_revenue == 0:
        return []

    rev = latest.net_revenue
    results = []

    def check(label, actual, low, high):
        pct = actual / rev
        if pct <= high:
            status = "good"
        elif pct <= high * 1.20:
            status = "watch"
        else:
            status = "high"
        results.append({
            "category": label,
            "actual_pct": round(pct * 100, 1),
            "benchmark_low": round(low * 100, 1),
            "benchmark_high": round(high * 100, 1),
            "status": status,
        })

    total_staff = latest.salaries_wages + latest.taxes_licenses * 0.5  # rough payroll
    check("Staff Salaries & Benefits", total_staff, 0.25, 0.30)
    check("Occupancy (Rent + Utilities)", latest.rents + latest.utilities, 0.06, 0.10)
    check("Dental Supplies", latest.dental_supplies, 0.05, 0.08)
    check("Lab Fees", latest.lab_fees, 0.05, 0.10)
    check("Advertising / Marketing", latest.advertising + latest.marketing_promotion, 0.02, 0.05)
    check("Office Supplies & Expense", latest.office_supplies + latest.postage + latest.printing, 0.01, 0.02)

    # Hygiene production
    if profile.total_production > 0:
        hyg_pct = profile.hygiene_production / profile.total_production * 100
        results.append({
            "category": "Hygiene Production % of Total",
            "actual_pct": round(hyg_pct, 1),
            "benchmark_low": 20.0,
            "benchmark_high": 30.0,
            "status": "good" if 20 <= hyg_pct <= 30 else "watch",
        })

    return results


def run_valuation(
    years: list[YearFinancials],
    profile: PracticeProfile,
    owner_insurance_addback: float = 0.0,
    acquisition_loan_rate: float = 0.05,
    acquisition_loan_years: int = 10,
) -> ValuationResult:
    """
    Master function — runs all three valuation methods and returns ValuationResult.

    INPUTS:
      years                   — list of YearFinancials, oldest first (up to 3)
      profile                 — PracticeProfile with qualitative attributes
      owner_insurance_addback — personal insurance run through practice (if known)
      acquisition_loan_rate   — for DSC ratio calculation (default 5%)
      acquisition_loan_years  — loan amortization period (default 10 years)

    HOW TO TEST:
      See __main__ block at bottom of this file.
      result = run_valuation(years, profile)
      print(result.blended_value)
    """
    market_rate = MARKET_RATE_BY_LOCATION.get(profile.location_type, 175_000)

    # --- Per-year SDE ---
    year_results = []
    sde_values = []
    rev_values = []
    wts = []

    for i, yr in enumerate(years):
        sde, adjustments = compute_sde(yr, market_rate, owner_insurance_addback)
        weight = i + 1   # oldest=1, middle=2, newest=3
        sde_values.append(sde)
        rev_values.append(yr.net_revenue)
        wts.append(weight)
        year_results.append({
            "year": yr.year,
            "net_revenue": yr.net_revenue,
            "reported_net_income": yr.reported_net_income,
            "sde": sde,
            "weight": weight,
            "adjustments": [
                {
                    "label": a.label,
                    "amount": a.amount,
                    "direction": a.direction,
                    "explanation": a.explanation,
                    "signed": a.signed_amount,
                }
                for a in adjustments
            ],
        })

    weighted_rev = weighted_average(rev_values, wts)
    weighted_sde = weighted_average(sde_values, wts)

    # --- Method 1: Revenue Multiple ---
    profile_score = score_practice_profile(profile)
    # Interpolate multiple within 65%–85% range based on profile score
    revenue_multiple = REVENUE_MULTIPLE_LOW + profile_score * (REVENUE_MULTIPLE_HIGH - REVENUE_MULTIPLE_LOW)
    method1_low  = weighted_rev * REVENUE_MULTIPLE_LOW
    method1_high = weighted_rev * REVENUE_MULTIPLE_HIGH
    method1_mid  = weighted_rev * revenue_multiple

    # --- Method 2: SDE Multiple ---
    method2_low  = weighted_sde * SDE_MULTIPLE_LOW
    method2_high = weighted_sde * SDE_MULTIPLE_HIGH
    method2_mid  = weighted_sde * SDE_MULTIPLE_MID

    # --- Method 3: Capitalization of Earnings ---
    # Matches Exhibit I of the Daplink/Professional Practice Consultants methodology:
    #   Weighted avg NET INCOME (not SDE) - FMV compensation for services rendered
    #   FMV compensation = 35% of weighted avg net income (per Exhibit I)
    #   Earnings subject to capitalization = weighted_net_income - fmv_comp
    #   Cap Rate Value = earnings_subject_to_cap / cap_rate (20%)
    net_incomes = [yr.reported_net_income for yr in years]
    weighted_net_income = weighted_average(net_incomes, wts)
    fmv_compensation = weighted_net_income * 0.35
    earnings_subject_to_cap = weighted_net_income - fmv_compensation
    method3_value = earnings_subject_to_cap / CAP_RATE

    # --- Blended Value (equal weight across three methods) ---
    blended_value = (method1_mid + method2_mid + method3_value) / 3

    # --- EBITDA (SDE - market rate doctor comp at 30% of doctor collections) ---
    # Approximate doctor collections as total revenue * 0.70 (rest is hygiene)
    latest_rev = years[-1].net_revenue if years else 0
    doctor_comp_30pct = latest_rev * 0.70 * 0.30
    ebitda = weighted_sde - doctor_comp_30pct

    # --- DSC Ratio ---
    # Debt service = annual payment on acquisition loan at appraised value
    pv = blended_value
    r = acquisition_loan_rate / 12
    n = acquisition_loan_years * 12
    monthly_payment = pv * r * (1 + r) ** n / ((1 + r) ** n - 1) if r > 0 else pv / n
    annual_debt_service = monthly_payment * 12
    income_taxes = (weighted_sde - annual_debt_service) * 0.25
    buyer_net = weighted_sde - annual_debt_service - income_taxes
    # Personal debt assumptions (from Daplink report footnotes)
    personal_debt = (2500 + 500 + 400) * 12   # mortgage + auto + revolving
    dsc_ratio = buyer_net / (annual_debt_service + personal_debt) if (annual_debt_service + personal_debt) > 0 else 0

    # --- Benchmarks and Growth ---
    benchmark_flags = compute_benchmarks(profile, years)
    growth_opps = identify_growth_opportunities(profile, years)

    return ValuationResult(
        practice_name=profile.practice_name,
        year_results=year_results,
        weighted_avg_revenue=weighted_rev,
        weighted_avg_sde=weighted_sde,
        market_rate_used=market_rate,
        method1_revenue_low=method1_low,
        method1_revenue_high=method1_high,
        method1_revenue_mid=method1_mid,
        method2_sde_low=method2_low,
        method2_sde_high=method2_high,
        method2_sde_mid=method2_mid,
        method3_cap_rate_value=method3_value,
        blended_value=blended_value,
        benchmark_flags=benchmark_flags,
        growth_opportunities=growth_opps,
        ebitda=ebitda,
        dsc_ratio=dsc_ratio,
    )


# ---------------------------------------------------------------------------
# Standalone test — run: python valuation_engine.py
# Uses Roselle Dental Center actuals from the uploaded valuation PDF
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("DAPLINK VALUATION ENGINE — DEMO (Roselle Dental Center)")
    print("=" * 60)

    # Roselle actuals from Exhibit II of the 2021 valuation PDF
    y2019 = YearFinancials(
        year=2019,
        gross_revenue=974_509, patient_refunds=4_768,
        compensation_of_officers=134_615,
        salaries_wages=223_214, taxes_licenses=33_833,
        repairs_maintenance=4_581, rents=56_654,
        advertising=20, dental_supplies=67_397, lab_fees=71_245,
        dues_subscriptions=3_754, computer_expenses=2_148,
        professional_fees=7_843, marketing_promotion=12_341,
        insurance=37_884, office_supplies=10_087,
        uniforms=1_835, bank_charges=3_927, utilities=14_967,
        depreciation=22_727, interest=678,
        reported_net_income=418_011,
    )

    y2020 = YearFinancials(
        year=2020,
        gross_revenue=836_920, patient_refunds=9_416,
        compensation_of_officers=162_885,
        salaries_wages=180_602, taxes_licenses=22_292,
        repairs_maintenance=6_364, rents=53_212,
        advertising=190, dental_supplies=50_098, lab_fees=58_416,
        dues_subscriptions=5_404, computer_expenses=1_678,
        professional_fees=6_553, marketing_promotion=3_624,
        insurance=3_000, office_supplies=3_700,
        uniforms=1_654, bank_charges=15_969, utilities=14_338,
        depreciation=12_049, interest=3_743, amortization=0,
        reported_net_income=400_410,
    )

    y2021 = YearFinancials(
        year=2021,
        gross_revenue=1_055_268, patient_refunds=5_713,
        compensation_of_officers=210_292,
        salaries_wages=224_048, taxes_licenses=25_399,
        repairs_maintenance=10_530, rents=62_200,
        advertising=579, dental_supplies=63_660, lab_fees=76_114,
        dues_subscriptions=4_547, computer_expenses=2_129,
        professional_fees=3_402, marketing_promotion=14_858,
        insurance=3_000, office_supplies=8_729,
        uniforms=1_323, bank_charges=16_478, utilities=16_315,
        depreciation=1_373, amortization=0,
        reported_net_income=516_244,
    )

    profile = PracticeProfile(
        practice_name="Roselle Dental Center, PC",
        location_type="suburban",
        specialty="General Dentistry",
        active_patients=1_200,
        new_patients_per_month=18,
        patient_mix_ffs_pct=0.60,
        patient_mix_ppo_pct=0.40,
        hygiene_production=262_000,
        total_production=1_049_555,
        total_operatories=4,
        equipped_operatories=4,
        has_digital_xray=True,
        has_intraoral_camera=True,
        monthly_rent=5_183,
        lease_expiration_years=3.0,
        total_ar=85_000,
        over_90_day_ar=12_000,
    )

    result = run_valuation([y2019, y2020, y2021], profile, owner_insurance_addback=34_773)

    print(f"\nPractice: {result.practice_name}")
    print(f"Market Rate Used: ${result.market_rate_used:,.0f}")
    print(f"Weighted Avg Revenue: ${result.weighted_avg_revenue:,.0f}")
    print(f"Weighted Avg SDE:     ${result.weighted_avg_sde:,.0f}")
    print(f"\nMethod 1 (Revenue): ${result.method1_revenue_low:,.0f} – ${result.method1_revenue_high:,.0f}  (mid: ${result.method1_revenue_mid:,.0f})")
    print(f"Method 2 (SDE):     ${result.method2_sde_low:,.0f} – ${result.method2_sde_high:,.0f}  (mid: ${result.method2_sde_mid:,.0f})")
    print(f"Method 3 (Cap Rate):${result.method3_cap_rate_value:,.0f}")
    print(f"\n>>> BLENDED VALUE: ${result.blended_value:,.0f} <<<")
    print(f"EBITDA: ${result.ebitda:,.0f}")
    print(f"DSC Ratio: {result.dsc_ratio:.2f}x")
    print(f"\nGrowth Opportunities Flagged: {sum(1 for o in result.growth_opportunities if o['flagged'])}/10")
    print(f"\n(Daplink 2021 report showed $972,435 — engine should be in the same range)")
