# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    msme_udyam_no = fields.Char(
        string="MSME/UDYAM No.",
        compute="_compute_msme_udyam_no",
        inverse="_inverse_msme_udyam_no",
        store=True,
        readonly=False,
        copy=False,
    )

    @api.depends('l10n_in_pan_entity_id', 'l10n_in_pan_entity_id.msme_number')
    def _compute_msme_udyam_no(self):
        for company in self:
            if company.l10n_in_pan_entity_id:
                company.msme_udyam_no = company.l10n_in_pan_entity_id.msme_number

    def _inverse_msme_udyam_no(self):
        for company in self:
            value = company.msme_udyam_no
            # Link or create the PAN entity from an Indian GSTIN so l10n_in stays in sync.
            if (
                not company.l10n_in_pan_entity_id
                and company.country_code == 'IN'
                and company.vat
                and len(company.vat) >= 12
            ):
                company.partner_id._set_l10n_in_pan_tan_from_vat()
            if company.l10n_in_pan_entity_id and company.l10n_in_pan_entity_id.msme_number != value:
                company.l10n_in_pan_entity_id.msme_number = value
