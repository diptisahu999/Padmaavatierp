# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.addons.padmaavati_sales.models.sale_order import format_inr


class QuotationReportWizard(models.TransientModel):
    _name = 'padmaavati.quotation.report.wizard'
    _description = 'Quotation Reports Wizard'

    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    partner_id = fields.Many2one('res.partner', string='Party / Customer')
    allowed_product_ids = fields.Many2many(
        'product.product',
        compute='_compute_allowed_product_ids',
    )
    product_id = fields.Many2one('product.product', string='Item / Product')

    @api.depends('partner_id')
    def _compute_allowed_product_ids(self):
        Partner = self.env['res.partner']
        for rec in self:
            if rec.partner_id:
                product_ids, _ = Partner._get_party_product_ids(
                    partner=rec.partner_id,
                    party_type='customer',
                    include_purchase=False,
                    include_invoices=False,
                )
                rec.allowed_product_ids = self.env['product.product'].browse(product_ids)
            else:
                rec.allowed_product_ids = self.env['product.product'].search([
                    ('active', '=', True),
                    ('sale_ok', '=', True),
                ])

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.product_id and self.product_id not in self.allowed_product_ids:
            self.product_id = False
    report_mode = fields.Selection([
        ('all', 'All Quotations'),
        ('pending', 'Pending Quotations (Draft / Sent)'),
        ('converted', 'Converted to Sales Order'),
        ('cancelled', 'Cancelled Quotations'),
    ], string='Report Type', default='all', required=True)
    group_by = fields.Selection([
        ('date', 'Date-wise'),
        ('party', 'Party-wise'),
        ('conversion', 'Quotation-wise Conversion'),
    ], string='View / Sort By', default='date', required=True)
    search_text = fields.Char(string='Search (Quotation No. / Party)')

    def _get_domain(self):
        self.ensure_one()
        domain = []
        if self.date_from:
            domain.append(('date_order', '>=', fields.Datetime.to_string(
                fields.Datetime.from_string(f'{self.date_from} 00:00:00')
            )))
        if self.date_to:
            domain.append(('date_order', '<=', fields.Datetime.to_string(
                fields.Datetime.from_string(f'{self.date_to} 23:59:59')
            )))
        if self.partner_id:
            domain.append(('partner_id', '=', self.partner_id.id))
        if self.product_id:
            domain.append(('order_line.product_id', '=', self.product_id.id))

        if self.report_mode == 'pending':
            domain.append(('state', 'in', ('draft', 'sent')))
        elif self.report_mode == 'converted':
            domain.append(('state', '=', 'sale'))
        elif self.report_mode == 'cancelled':
            domain.append(('state', '=', 'cancel'))

        if self.search_text:
            s = self.search_text.strip()
            domain += [
                '|', '|',
                ('name', 'ilike', s),
                ('partner_id.name', 'ilike', s),
                ('order_line.product_id.name', 'ilike', s),
            ]
        return domain

    def get_report_data(self):
        self.ensure_one()
        order_str = 'partner_id asc, date_order desc' if self.group_by == 'party' else 'date_order desc, id desc'
        orders = self.env['sale.order'].search(self._get_domain(), order=order_str)

        state_map = {
            'draft': 'Pending (Quotation)',
            'sent': 'Pending (Sent)',
            'sale': 'Converted to SO',
            'cancel': 'Cancelled',
        }

        rows = []
        total_created_count = len(orders)
        total_created_value = 0.0
        pending_count = 0
        pending_value = 0.0
        converted_count = 0
        converted_value = 0.0
        cancelled_count = 0
        cancelled_value = 0.0

        for idx, o in enumerate(orders, 1):
            amt = float(o.amount_total or 0.0)
            total_created_value += amt
            if o.state in ('draft', 'sent'):
                pending_count += 1
                pending_value += amt
            elif o.state == 'sale':
                converted_count += 1
                converted_value += amt
            elif o.state == 'cancel':
                cancelled_count += 1
                cancelled_value += amt

            is_converted = (o.state == 'sale')
            rows.append({
                'sr_no': idx,
                'quotation_no': o.name,
                'date': o.date_order.strftime('%d-%b-%Y') if o.date_order else '-',
                'validity_date': o.validity_date.strftime('%d-%b-%Y') if o.validity_date else '-',
                'party': o.partner_id.name or '-',
                'status': state_map.get(o.state, o.state),
                'state': o.state,
                'untaxed': format_inr(o.amount_untaxed),
                'tax': format_inr(o.amount_tax),
                'amount': amt,
                'amount_fmt': format_inr(amt),
                'converted_so': o.name if is_converted else '-',
                'so_date': o.date_order.strftime('%d-%b-%Y') if is_converted and o.date_order else '-',
                'so_value_fmt': format_inr(amt) if is_converted else '-',
            })

        conversion_pct = round((converted_count / total_created_count) * 100.0, 1) if total_created_count else 0.0

        return {
            'rows': rows,
            'summary': {
                'total_count': total_created_count,
                'total_value_fmt': format_inr(total_created_value),
                'pending_count': pending_count,
                'pending_value_fmt': format_inr(pending_value),
                'converted_count': converted_count,
                'converted_value_fmt': format_inr(converted_value),
                'cancelled_count': cancelled_count,
                'cancelled_value_fmt': format_inr(cancelled_value),
                'conversion_pct': conversion_pct,
            },
        }

    def action_view_records(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Quotations',
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': self._get_domain(),
            'target': 'current',
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('padmaavati_reports.action_report_quotation_summary').report_action(self)

    def action_export_excel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/padmaavati_reports/excel/quotation/{self.id}',
            'target': 'self',
        }

    @api.model
    def get_filter_suggestions(self, field_name, query='', wizard_vals=None):
        """Return live dropdown suggestions for Quotation No., Party, or Item search."""
        if field_name != 'search_text':
            return []
        wizard_vals = wizard_vals or {}
        q = (query or '').strip()
        q_lower = q.lower()
        dom = []
        mode = wizard_vals.get('report_mode')
        if mode == 'pending':
            dom.append(('state', 'in', ('draft', 'sent')))
        elif mode == 'converted':
            dom.append(('state', '=', 'sale'))
        elif mode == 'cancelled':
            dom.append(('state', '=', 'cancel'))
        if wizard_vals.get('partner_id'):
            dom.append(('partner_id', '=', int(wizard_vals['partner_id'])))
        if wizard_vals.get('product_id'):
            dom.append(('order_line.product_id', '=', int(wizard_vals['product_id'])))
        if q:
            dom += ['|', '|', ('name', 'ilike', q), ('partner_id.name', 'ilike', q), ('order_line.product_id.name', 'ilike', q)]

        orders = self.env['sale.order'].search(dom, order='date_order desc, id desc', limit=30)
        seen = set()
        results = []
        for o in orders:
            if o.name and o.name not in seen and (not q_lower or q_lower in o.name.lower()):
                seen.add(o.name)
                results.append({'value': o.name, 'label': f'{o.name} — {o.partner_id.name or ""}'})
            if o.partner_id and o.partner_id.name and o.partner_id.name not in seen and (not q_lower or q_lower in o.partner_id.name.lower()):
                seen.add(o.partner_id.name)
                results.append({'value': o.partner_id.name, 'label': f'{o.partner_id.name} (Party)'})
            if len(results) >= 25:
                break
        return results[:25]
