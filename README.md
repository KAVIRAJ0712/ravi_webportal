### Ravi Webportal

Ravi Products distributor portal: distributors sign in, see their prices and outstanding, fill an
automatic cart and send draft Sales Orders, and follow their orders and invoices. The pages are
Frappe Builder pages (`builder_files`), fed by `website/builder_data.py` and the `api` methods.
Requires ERPNext (version 16) and Frappe Builder 1.40.1 or later: the pages get their data through
Builder's `builder_page_data` hook.

### Installation

You can install this app using the [bench](https://github.com/frappe/bench) CLI:

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/KAVIRAJ0712/ravi_webportal --branch main
bench --site $SITE install-app ravi_webportal
```

#### Beside the Ravi Products website

The portal lives under `/dealer`: `/dealer` is its home page, then `/dealer/cart`, `/dealer/wishlist`,
`/dealer/account` (orders, invoices, log in) and so on. The rest of the site belongs to the Ravi
Products website (the `ravi_products` app), which can be installed on the same site. The two share
no records: the portal has its own settings (Ravi Portal Settings), workspace (Ravi Portal), Builder
components ("Ravi Portal Header" and the others) and client scripts ("Ravi Portal Core JS" and the
others), and gives page data only to its own pages, so the website's pages stay cached.
Distributors (the Customer role) land on `/dealer` when they log in.

Staff choose what distributors see on the Item form's Webportal tab (Show on Webportal, Webportal
Display Order, Net Weight / Size), and set up categories in Item Group's Webportal section. These
fields were once named for the website (Show on Website, `ravi_show_on_website`), a name the Ravi
Products website used for its own catalogue; the `rename_website_fields` patch moves a site to the
new names and keeps its ticks.

#### Sites that had the portal in another app

The portal lived in the `ravi_products` app, then in `rp_vintrosys`, as the module "Ravi Products".
Installing this app on such a site takes the portal over (`setup/take_over.py`): the module becomes
"Ravi Webportal" with its DocTypes and data, "Ravi Shop Settings" becomes "Ravi Portal Settings",
and the Builder pages, scripts and project folder are re-filed under this app. First update the old
app to a version without the portal, or remove it with `bench --site $SITE remove-from-installed-apps
<app>`; the install refuses while an installed app's "Ravi Products" module still ships the portal.
A "Ravi Products" module without it (the website) is left alone. Do not run `bench migrate` between
removing the old app's code and installing this app: Frappe would delete the portal's DocTypes as
orphans.

Never `uninstall-app ravi_webportal` on a site with real data: uninstalling deletes the module's
DocTypes and their records.

### Contributing

This app uses `pre-commit` for code formatting and linting. Please [install pre-commit](https://pre-commit.com/#installation) and enable it for this repository:

```bash
cd apps/ravi_webportal
pre-commit install
```

Pre-commit is configured to use the following tools for checking and formatting your code:

- ruff
- eslint
- prettier
- pyupgrade

### License

mit
