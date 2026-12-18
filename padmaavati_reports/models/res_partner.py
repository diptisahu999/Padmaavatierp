# -*- coding: utf-8 -*-
from odoo import models, fields


class ResPartner(models.Model):
    _inherit = 'res.partner'

    mobile = fields.Char(
        string='Mobile',
        tracking=True,
        help='Mobile phone number of the contact/party',
    )
