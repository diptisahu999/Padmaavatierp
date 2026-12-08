# -*- coding: utf-8 -*-
{
    'name': 'Padmaavati Contacts & Tally Migration',
    'version': '19.0.1.0.0',
    'category': 'Contacts',
    'summary': 'Migrate Tally Sundry Debtors / Creditors Excel data into Odoo Contacts',
    'description': """
Padmaavati Contacts & Tally Migration
=====================================
* Automatically migrates Tally party master data (data/tally_contacts.xlsx) into Contacts on install
* Provides an Import Tally Contacts wizard under Contacts -> Configuration for future Excel imports
* Maps Party Name, Address, PIN Code, State, Country, GST Registration Type, and GSTIN/UIN
    """,
    'author': 'Techvizor',
    'depends': [
        'contacts',
        'account',
        'l10n_in',
    ],
    'data': [
        'security/ir.model.access.csv',
        'views/tally_import_wizard_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'post_init_hook': 'post_init_hook',
    'license': 'LGPL-3',
}
