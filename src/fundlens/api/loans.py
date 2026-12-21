"""The columns of `gold.committee_loan` a `Loan` response holds (every-FEC-dollar spec §9,
NEU-3154), which the committee and candidate routes both select."""

# Qualified, so a route joining another table reads them from the loan.
LOAN_COLUMNS = ", ".join(
    f"committee_loan.{column}"
    for column in (
        "lender_name",
        "lender_entity_type",
        "lender_committee_id",
        "lender_candidate_id",
        "is_candidate_loan",
        "original_amount",
        "balance",
        "balance_as_of",
        "incurred_date",
        "due_date",
        "interest_rate",
        "is_secured",
        "collateral",
        "guarantors",
    )
)
