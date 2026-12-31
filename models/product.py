from extensions import db


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, nullable=False)
    category = db.Column(db.String, nullable=False)
    price = db.Column(db.Integer, nullable=False)
    stock = db.Column(db.Integer, nullable=False)
    image = db.Column(db.String, default="")
    description = db.Column(db.String, default="")
    active = db.Column(db.Boolean, nullable=False, default=True)

    __table_args__ = (
        db.CheckConstraint("price >= 0", name="ck_products_price"),
        db.CheckConstraint("stock >= 0", name="ck_products_stock"),
    )

    order_items = db.relationship("OrderItem", back_populates="product", lazy=True)
    reviews = db.relationship("Review", back_populates="product", lazy=True)

    def __getitem__(self, key):
        return getattr(self, key)

    def __repr__(self):
        return f"<Product {self.name}>"
