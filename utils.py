def vnd(n):
    return f"{n:,.0f}".replace(",", ".") + "₫"


def an_email(email):
    if not email or "@" not in email:
        return email

    ten, mien = email.split("@", 1)
    if len(ten) <= 2:
        return "*" * len(ten) + "@" + mien

    return ten[:2] + "*" * (len(ten) - 2) + "@" + mien
