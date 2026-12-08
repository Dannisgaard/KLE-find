"""Domænefejl og deres oversættelse til HTTP-statuskoder."""


class KleFindFejl(Exception):
    """Basisklasse for alle domænefejl i KLE-Find."""

    status_kode: int = 500
    kode: str = "intern_fejl"


class IkkeFundetFejl(KleFindFejl):
    """Et KLE-element med det angivne nummer findes ikke."""

    status_kode = 404
    kode = "ikke_fundet"


class CprFundetFejl(KleFindFejl):
    """Teksten indeholder CPR-numre og må ikke sendes videre.

    Bærer kun antal og positioner — aldrig selve numrene.
    """

    status_kode = 422
    kode = "cpr_fundet"

    def __init__(self, antal_fund: int, positioner: list[tuple[int, int]]) -> None:
        self.antal_fund = antal_fund
        self.positioner = positioner
        super().__init__(
            f"Teksten indeholder {antal_fund} mulige CPR-numre og blev ikke sendt videre. "
            "Fjern dem og prøv igen."
        )


class UnderstoettesIkkeFejl(KleFindFejl):
    """Filtypen understøttes ikke."""

    status_kode = 415
    kode = "filtype_understoettes_ikke"


class ForStorFejl(KleFindFejl):
    """Filen eller teksten overskrider den tilladte størrelse."""

    status_kode = 413
    kode = "for_stor"


class IndlaesningIGangFejl(KleFindFejl):
    """En KLE-indlæsning kører allerede."""

    status_kode = 409
    kode = "indlaesning_i_gang"
