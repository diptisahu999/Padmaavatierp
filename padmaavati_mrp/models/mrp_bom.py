# -*- coding: utf-8 -*-
from odoo import models, fields, api


class MrpBomLine(models.Model):
    _inherit = 'mrp.bom.line'

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id',
    )
    material_price = fields.Monetary(
        string='Cost',
        currency_field='currency_id',
        compute='_compute_material_price',
        help='Component unit cost price (from Product Cost / standard_price)',
    )

    @api.depends('company_id', 'bom_id.company_id')
    def _compute_currency_id(self):
        default_currency = self.env.company.currency_id
        for line in self:
            company = line.company_id or line.bom_id.company_id
            line.currency_id = company.currency_id or default_currency

    @api.depends(
        'product_id',
        'product_id.standard_price',
        'product_id.uom_id',
        'product_uom_id',
        'company_id',
        'bom_id.company_id',
    )
    def _compute_material_price(self):
        for line in self:
            if not line.product_id:
                line.material_price = 0.0
                continue
            company = line.company_id or line.bom_id.company_id or self.env.company
            unit_cost = line.product_id.with_company(company).standard_price
            if (
                line.product_uom_id
                and line.product_id.uom_id
                and line.product_uom_id != line.product_id.uom_id
            ):
                unit_cost = line.product_id.uom_id._compute_price(unit_cost, line.product_uom_id)
            line.material_price = unit_cost
