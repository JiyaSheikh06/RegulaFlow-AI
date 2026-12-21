"""Regulatory AREAS the agent searches for every business.

These are search topics only. They are NOT legal claims. Whether an area applies to a
business is decided later, from retrieved official text. To cover a new topic, add an
Area here (no other code changes needed).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
    key: str
    name: str
    queries: tuple[str, ...]


AREAS: tuple[Area, ...] = (
    Area("licensing", "Food business licensing and registration", (
        "licence required to operate a food business",
        "registration of a food business with the Food Authority")),
    Area("premises", "Hygiene and sanitary conditions of food premises", (
        "hygiene and sanitary requirements for food premises",
        "cleanliness of kitchen equipment and storage of food")),
    Area("handlers", "Food handlers and staff health", (
        "medical fitness and personal hygiene of food handlers",
        "food business operator responsibility for employees")),
    Area("quality", "Food safety, adulteration and quality standards", (
        "adulterated or unsafe food prohibited",
        "standards for quality and purity of food")),
    Area("labelling", "Packaging, labelling and food contact materials", (
        "labelling requirements for packaged food",
        "food packaging and contact materials")),
    Area("oil_waste", "Used cooking oil and food waste", (
        "disposal of used cooking oil",
        "disposal of excess food and food waste")),
    Area("product", "Product registration and food recall", (
        "registration of a food product",
        "recall of unsafe food from the market")),
    Area("environment", "Environmental protection", (
        "environmental protection pollution waste discharge obligations",
        "environmental approval or permission for an establishment")),
    Area("sales_tax", "Sales tax on services and goods", (
        "sales tax registration and return filing",
        "tax on services provided by restaurants")),
    Area("income_tax", "Income tax registration and returns", (
        "registration and return filing for income tax",
        "withholding tax obligations of a business")),
    Area("inspection", "Inspections, notices and penalties", (
        "powers of food safety officers to inspect premises",
        "improvement notice and penalty for food business operator")),
)