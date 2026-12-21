from . import auth, inventory, misc, products, purchases, refunds, sales, stats

BLUEPRINTS = (
    auth.bp,
    products.bp,
    purchases.bp,
    sales.bp,
    refunds.bp,
    inventory.bp,
    stats.bp,
    misc.bp,
)


def register_blueprints(app):
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
