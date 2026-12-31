from extensions import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String, unique=True, nullable=False)
    password = db.Column(db.String, nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False)

    orders = db.relationship("Order", back_populates="user", lazy=True)
    reviews = db.relationship("Review", back_populates="user", lazy=True)

    def __getitem__(self, key):
        return getattr(self, key)

    def __repr__(self):
        return f"<User {self.email}>"
