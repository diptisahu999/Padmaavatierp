# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.addons.padmaavati_sales.models.sale_order import format_inr


class SaleOrderReportWizard(models.TransientModel):
    _name = 'padmaavati.sale.order.report.wizard'
    _description = 'Sales Order Reports Wizard'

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
                    sale_states=['sale'],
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
        ('all', 'All Sales Orders'),
        ('pending', 'Pending Sales Orders (Balance > 0)'),
        ('completed', 'Completed Sales Orders (Fully Delivered)'),
    ], string='Report Type', default='all', required=True)
    group_by = fields.Selection([
        ('order', 'Date / Order-wise'),
        ('party', 'Party-wise'),
        ('item', 'Item-wise'),
    ], string='Report View', default='order', required=True)
    search_text = fields.Char(string='Search (SO No. / Party / Item)')

    def _get_order_domain(self):
        self.ensure_one()
        domain = [('state', '=', 'sale')]
        if self.date_from:
            domain.append(('date_order', '>=', f'{self.date_from} 00:00:00'))
        if self.date_to:
            domain.append(('date_order', '<=', f'{self.date_to} 23:59:59'))
        if self.partner_id:
            domain.append(('partner_id', '=', self.partner_id.id))
        if self.product_id:
            domain.append(('order_line.product_id', '=', self.product_id.id))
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
        orders = self.env['sale.order'].search(self._get_order_domain(), order='date_order desc, id desc')

        rows = []
        total_order_qty = 0.0
        total_delivered_qty = 0.0
        total_balance_qty = 0.0
        total_value = 0.0
        pending_orders = set()
        completed_orders = set()

        if self.group_by == 'item':
            # Item-wise line breakdown
            lines = self.env['sale.order.line'].search([
                ('order_id', 'in', orders.ids),
                ('display_type', '=', False),
            ], order='product_id asc, id desc')
            if self.product_id:
                lines = lines.filtered(lambda l: l.product_id == self.product_id)
            if self.search_text:
                s = self.search_text.strip().lower()
                lines = lines.filtered(
                    lambda l: s in (l.order_id.name or '').lower()
                    or s in (l.order_id.partner_id.name or '').lower()
                    or s in (l.product_id.name or '').lower()
                    or s in (l.product_id.default_code or '').lower()
                    or s in (l.product_id.sap_code or '').lower()
                )

            for line in lines:
                ord_qty = float(line.product_uom_qty or 0.0)
                del_qty = float(line.qty_delivered or 0.0)
                bal_qty = max(0.0, ord_qty - del_qty)
                if self.report_mode == 'pending' and bal_qty <= 0.0001:
                    continue
                if self.report_mode == 'completed' and bal_qty > 0.0001:
                    continue

                status = 'Completed' if bal_qty <= 0.0001 else ('Partial' if del_qty > 0 else 'Pending')
                if status == 'Completed':
                    completed_orders.add(line.order_id.id)
                else:
                    pending_orders.add(line.order_id.id)

                val = float(line.price_total or 0.0)
                total_order_qty += ord_qty
                total_delivered_qty += del_qty
                total_balance_qty += bal_qty
                total_value += val

                rows.append({
                    'sr_no': len(rows) + 1,
                    'so_no': line.order_id.name,
                    'date': line.order_id.date_order.strftime('%d-%b-%Y') if line.order_id.date_order else '-',
                    'party': line.order_id.partner_id.name or '-',
                    'item_code': line.product_id.sap_code or line.product_id.default_code or '-',
                    'item_name': line.product_id.name or line.name,
                    'uom': line.product_uom_id.name or 'Nos',
                    'order_qty': ord_qty,
                    'delivered_qty': del_qty,
                    'balance_qty': bal_qty,
                    'amount_fmt': format_inr(val),
                    'status': status,
                })
        else:
            # Order-wise or Party-wise summary
            sorted_orders = orders.sorted(
                key=lambda o: (
                    o.partner_id.name or '',
                    fields.Datetime.to_string(o.date_order) if o.date_order else '',
                ) if self.group_by == 'party' else (
                    fields.Datetime.to_string(o.date_order) if o.date_order else '',
                    o.name or '',
                ),
                reverse=(self.group_by != 'party'),
            )
            for o in sorted_orders:
                product_lines = o.order_line.filtered(lambda l: not l.display_type)
                if self.product_id:
                    product_lines = product_lines.filtered(lambda l: l.product_id == self.product_id)

                ord_qty = sum(float(l.product_uom_qty or 0.0) for l in product_lines)
                del_qty = sum(float(l.qty_delivered or 0.0) for l in product_lines)
                bal_qty = max(0.0, ord_qty - del_qty)

                if self.report_mode == 'pending' and bal_qty <= 0.0001:
                    continue
                if self.report_mode == 'completed' and bal_qty > 0.0001:
                    continue

                status = 'Completed' if bal_qty <= 0.0001 else ('Partial' if del_qty > 0 else 'Pending')
                if status == 'Completed':
                    completed_orders.add(o.id)
                else:
                    pending_orders.add(o.id)

                val = float(o.amount_total or 0.0)
                total_order_qty += ord_qty
                total_delivered_qty += del_qty
                total_balance_qty += bal_qty
                total_value += val

                rows.append({
                    'sr_no': len(rows) + 1,
                    'so_no': o.name,
                    'date': o.date_order.strftime('%d-%b-%Y') if o.date_order else '-',
                    'party': o.partner_id.name or '-',
                    'item_code': '-',
                    'item_name': f"{len(product_lines)} item(s)",
                    'uom': '-',
                    'order_qty': ord_qty,
                    'delivered_qty': del_qty,
                    'balance_qty': bal_qty,
                    'amount_fmt': format_inr(val),
                    'status': status,
                })

        return {
            'rows': rows,
            'is_item_view': self.group_by == 'item',
            'summary': {
                'total_rows': len(rows),
                'pending_orders': len(pending_orders),
                'completed_orders': len(completed_orders),
                'total_order_qty': total_order_qty,
                'total_delivered_qty': total_delivered_qty,
                'total_balance_qty': total_balance_qty,
                'total_value_fmt': format_inr(total_value),
            },
        }

    def action_view_records(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Sales Orders',
            'res_model': 'sale.order',
            'view_mode': 'list,form',
            'domain': self._get_order_domain(),
            'target': 'current',
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('padmaavati_reports.action_report_sale_order_summary').report_action(self)

    def action_export_excel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/padmaavati_reports/excel/sale_order/{self.id}',
            'target': 'self',
        }

    @api.model
    def get_filter_suggestions(self, field_name, query='', wizard_vals=None):
        """Return live dropdown suggestions for SO No., Party, or Item search."""
        if field_name != 'search_text':
            return []
        wizard_vals = wizard_vals or {}
        q = (query or '').strip()
        q_lower = q.lower()
        dom = [('state', '=', 'sale')]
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
