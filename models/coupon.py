from extensions import db


class Coupon(db.Model):
    __tablename__ = "coupons"

    code = db.Column(db.String, primary_key=True)
    kind = db.Column(db.String, nullable=False)
    value = db.Column(db.Integer, nullable=False)
    min_total = db.Column(db.Integer, nullable=False, default=0)
    max_uses = db.Column(db.Integer)
    used = db.Column(db.Integer, nullable=False, default=0)
    expires = db.Column(db.String)
    active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint(
            "kind IN ('percent', 'fixed')",
            name="ck_coupons_kind",
        ),
        db.CheckConstraint("value >= 0", name="ck_coupons_value"),
        db.CheckConstraint("min_total >= 0", name="ck_coupons_min_total"),
        db.CheckConstraint(
            "max_uses IS NULL OR max_uses >= 0",
            name="ck_coupons_max_uses",
        ),
        db.CheckConstraint("used >= 0", name="ck_coupons_used"),
        db.CheckConstraint(
            "kind != 'percent' OR value <= 100",
            name="ck_coupons_percent_value",
        ),
    )

    def __getitem__(self, key):
        return getattr(self, key)

    def __repr__(self):
        return f"<Coupon {self.code}>"
