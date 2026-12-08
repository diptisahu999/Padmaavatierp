# -*- coding: utf-8 -*-
import os
from . import models


def post_init_hook(env):
    """Import bundled Tally party master Excel file on module installation."""
    data_path = os.path.join(os.path.dirname(__file__), 'data', 'tally_contacts.xlsx')
    if os.path.exists(data_path):
        with open(data_path, 'rb') as fp:
            env['padmaavati.tally.contact.import.wizard']._import_tally_xlsx_bytes(fp.read())
