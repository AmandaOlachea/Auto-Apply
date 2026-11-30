"""Semantic locator contracts for our five local portal representations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FormAdapter:
    name: str
    name_label: str
    email_label: str
    resume_label: str
    next_button: str
    submit_button: str
    automatic: bool = True


class GreenhouseAdapter(FormAdapter):
    def __init__(self):
        super().__init__(
            "greenhouse",
            "Applicant name",
            "Email",
            "Resume/CV",
            "Continue",
            "Submit application",
        )


class LeverAdapter(FormAdapter):
    def __init__(self):
        super().__init__(
            "lever",
            "Full name",
            "Email address",
            "Attach résumé",
            "Next",
            "Submit your application",
        )


class AshbyAdapter(FormAdapter):
    def __init__(self):
        super().__init__(
            "ashby",
            "Your name",
            "Your email",
            "Upload CV",
            "Next section",
            "Send application",
        )


class WorkdayAdapter(FormAdapter):
    def __init__(self):
        super().__init__(
            "workday",
            "Legal name",
            "Contact email",
            "Résumé attachment",
            "Save and continue",
            "Submit",
            False,
        )


class GenericAdapter(FormAdapter):
    def __init__(self):
        super().__init__(
            "generic",
            "Full name",
            "Email address",
            "Résumé",
            "Continue",
            "Submit application",
        )


REGISTRY = {
    a.name: a
    for a in (
        GenericAdapter(),
        GreenhouseAdapter(),
        LeverAdapter(),
        AshbyAdapter(),
        WorkdayAdapter(),
    )
}
