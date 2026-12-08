# -*- coding: utf-8 -*-
from odoo import models, fields, api


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        compute='_compute_currency_id',
    )
    total_bom_cost = fields.Monetary(
        string='Total BoM Cost',
        currency_field='currency_id',
        compute='_compute_total_bom_cost',
        help='Total cost of all components in this Bill of Materials',
    )
    cost_per_unit = fields.Monetary(
        string='Cost per Unit',
        currency_field='currency_id',
        compute='_compute_cost_per_unit',
        help='Total BoM Cost divided by the BoM Quantity',
    )

    @api.depends('company_id')
    def _compute_currency_id(self):
        default_currency = self.env.company.currency_id
        for bom in self:
            bom.currency_id = bom.company_id.currency_id or default_currency

    @api.depends('bom_line_ids.total_cost', 'currency_id')
    def _compute_total_bom_cost(self):
        for bom in self:
            total = sum(bom.bom_line_ids.mapped('total_cost'))
            bom.total_bom_cost = bom.currency_id.round(total) if bom.currency_id else total

    @api.depends('total_bom_cost', 'product_qty', 'currency_id')
    def _compute_cost_per_unit(self):
        for bom in self:
            if bom.product_qty:
                unit_cost = bom.total_bom_cost / bom.product_qty
                bom.cost_per_unit = bom.currency_id.round(unit_cost) if bom.currency_id else unit_cost
            else:
                bom.cost_per_unit = 0.0

    def action_recompute_costs(self):
        """Recompute component and BoM cost fields from current product costs."""
        self.bom_line_ids._compute_currency_id()
        self.bom_line_ids._compute_material_price()
        self.bom_line_ids._compute_total_cost()
        self._compute_currency_id()
        self._compute_total_bom_cost()
        self._compute_cost_per_unit()
        return True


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
    total_cost = fields.Monetary(
        string='Total Cost',
        currency_field='currency_id',
        compute='_compute_total_cost',
        help='Total component cost (Cost x Quantity)',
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

    @api.depends('material_price', 'product_qty', 'currency_id')
    def _compute_total_cost(self):
        for line in self:
            amount = (line.material_price or 0.0) * (line.product_qty or 0.0)
            line.total_cost = line.currency_id.round(amount) if line.currency_id else amount
