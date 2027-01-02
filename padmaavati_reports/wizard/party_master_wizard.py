# -*- coding: utf-8 -*-
from odoo import models, fields, api


class PartyMasterWizard(models.TransientModel):
    _name = 'padmaavati.party.master.wizard'
    _description = 'Party Master Report Wizard'

    party_type = fields.Selection([
        ('all', 'All Parties (Customers & Vendors)'),
        ('customer', 'Customers Only'),
        ('supplier', 'Vendors / Suppliers Only'),
    ], string='Party Type', default='all', required=True)
    allowed_partner_ids = fields.Many2many(
        'res.partner',
        compute='_compute_allowed_partner_ids',
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Party Name',
        help='Type A-Z to search and select a party matching the selected Party Type',
    )
    state_id = fields.Many2one('res.country.state', string='State')
    city = fields.Char(string='City')
    allowed_product_ids = fields.Many2many(
        'product.product',
        compute='_compute_allowed_product_ids',
    )
    product_id = fields.Many2one(
        'product.product',
        string='Item / Product',
        help='Shows only purchase & sale items linked to the selected party',
    )
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    search_text = fields.Char(string='Search (Name / GSTIN / Email / Phone)')

    def _get_party_type_domain(self):
        self.ensure_one()
        domain = [('active', '=', True), ('parent_id', '=', False)]
        if self.party_type == 'customer':
            domain.append(('customer_rank', '>', 0))
        elif self.party_type == 'supplier':
            domain.append(('supplier_rank', '>', 0))
        else:
            domain += ['|', '|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0), ('is_company', '=', True)]
        if self.state_id:
            domain.append(('state_id', '=', self.state_id.id))
        return domain

    @api.depends('party_type', 'state_id')
    def _compute_allowed_partner_ids(self):
        for rec in self:
            rec.allowed_partner_ids = self.env['res.partner'].search(
                rec._get_party_type_domain(),
                order='name asc',
            )

    @api.depends('party_type', 'partner_id')
    def _compute_allowed_product_ids(self):
        Partner = self.env['res.partner']
        for rec in self:
            product_ids, _ = Partner._get_party_product_ids(
                partner=rec.partner_id,
                party_type=rec.party_type,
            )
            rec.allowed_product_ids = self.env['product.product'].browse(product_ids)

    @api.onchange('party_type', 'state_id')
    def _onchange_party_type_or_state(self):
        if self.partner_id and self.partner_id not in self.allowed_partner_ids:
            self.partner_id = False
        if self.product_id and self.product_id not in self.allowed_product_ids:
            self.product_id = False

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.product_id and self.product_id not in self.allowed_product_ids:
            self.product_id = False

    def _get_domain(self):
        self.ensure_one()
        domain = self._get_party_type_domain()
        if self.partner_id:
            domain.append(('id', '=', self.partner_id.id))
        if self.city:
            domain.append(('city', 'ilike', self.city.strip()))
        if self.date_from:
            domain.append(('create_date', '>=', f'{self.date_from} 00:00:00'))
        if self.date_to:
            domain.append(('create_date', '<=', f'{self.date_to} 23:59:59'))
        if self.product_id:
            matched_ids = set(
                self.env['sale.order.line'].search([
                    ('product_id', '=', self.product_id.id),
                    ('order_id.state', '!=', 'cancel'),
                ]).mapped('order_id.partner_id').ids
            )
            matched_ids.update(
                self.env['account.move.line'].search([
                    ('product_id', '=', self.product_id.id),
                    ('move_id.move_type', 'in', ('out_invoice', 'out_refund', 'in_invoice', 'in_refund')),
                    ('move_id.state', '!=', 'cancel'),
                ]).mapped('move_id.partner_id').ids
            )
            if 'purchase.order.line' in self.env:
                matched_ids.update(
                    self.env['purchase.order.line'].search([
                        ('product_id', '=', self.product_id.id),
                        ('order_id.state', '!=', 'cancel'),
                    ]).mapped('order_id.partner_id').ids
                )
            matched_ids.update(
                self.env['product.supplierinfo'].search([
                    ('product_tmpl_id', '=', self.product_id.product_tmpl_id.id),
                ]).mapped('partner_id').ids
            )
            domain.append(('id', 'in', list(matched_ids)))
        if self.search_text:
            s = self.search_text.strip()
            domain += [
                '|', '|', '|', '|',
                ('name', 'ilike', s),
                ('vat', 'ilike', s),
                ('email', 'ilike', s),
                ('phone', 'ilike', s),
                ('mobile', 'ilike', s),
            ]
        return domain

    def _format_address(self, partner):
        parts = [
            partner.street,
            partner.street2,
            partner.city,
            partner.state_id.name if partner.state_id else None,
            partner.zip,
        ]
        return ', '.join([p for p in parts if p]) or '-'

    def get_report_data(self):
        self.ensure_one()
        partners = self.env['res.partner'].search(self._get_domain(), order='name asc')
        rows = []
        for idx, p in enumerate(partners, 1):
            invoice_child = p.child_ids.filtered(lambda c: c.type == 'invoice')[:1]
            delivery_child = p.child_ids.filtered(lambda c: c.type == 'delivery')[:1]
            contact_child = p.child_ids.filtered(lambda c: c.type == 'contact')[:1]

            billing_partner = invoice_child or p
            shipping_partner = delivery_child or p
            contact_person = contact_child.name if contact_child else (p.name if not p.is_company else '-')
            mobile = p.mobile or (contact_child.mobile if contact_child else '') or '-'
            phone = p.phone or (contact_child.phone if contact_child else '') or '-'
            state_name = p.state_id.name if p.state_id else '-'
            state_code = (
                (p.state_id.l10n_in_tin if 'l10n_in_tin' in p.state_id._fields else False)
                or p.state_id.code
            ) if p.state_id else '-'

            rows.append({
                'sr_no': idx,
                'name': p.name or '-',
                'gstin': p.vat or '-',
                'billing_address': self._format_address(billing_partner),
                'shipping_address': self._format_address(shipping_partner),
                'contact_person': contact_person,
                'mobile': mobile,
                'phone': phone,
                'email': p.email or '-',
                'state': state_name,
                'state_code': state_code,
                'city': p.city or '-',
                'zip': p.zip or '-',
            })

        return {
            'rows': rows,
            'total_parties': len(rows),
        }

    def action_view_records(self):
        self.ensure_one()
        list_view = self.env.ref('padmaavati_reports.view_party_master_list')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Complete Party Master List',
            'res_model': 'res.partner',
            'view_mode': 'list,kanban,form',
            'views': [(list_view.id, 'list'), (False, 'kanban'), (False, 'form')],
            'domain': self._get_domain(),
            'target': 'current',
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('padmaavati_reports.action_report_party_master').report_action(self)

    def action_export_excel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/padmaavati_reports/excel/party/{self.id}',
            'target': 'self',
        }

    @api.model
    def get_filter_suggestions(self, field_name, query='', wizard_vals=None):
        """Return live dropdown suggestions for City and Search text filters."""
        wizard_vals = wizard_vals or {}
        q = (query or '').strip()
        q_lower = q.lower()
        party_type = wizard_vals.get('party_type') or 'all'
        dom = [('active', '=', True), ('parent_id', '=', False)]
        if party_type == 'customer':
            dom.append(('customer_rank', '>', 0))
        elif party_type == 'supplier':
            dom.append(('supplier_rank', '>', 0))
        else:
            dom += ['|', '|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0), ('is_company', '=', True)]
        if wizard_vals.get('state_id'):
            dom.append(('state_id', '=', int(wizard_vals['state_id'])))
        if wizard_vals.get('partner_id'):
            dom.append(('id', '=', int(wizard_vals['partner_id'])))

        partners = self.env['res.partner'].search(dom, order='name asc')

        if field_name == 'city':
            counts = {}
            for p in partners:
                if p.city:
                    c = p.city.strip()
                    if not q_lower or q_lower in c.lower():
                        counts[c] = counts.get(c, 0) + 1
            return [
                {'value': city, 'label': f'{city} ({cnt})'}
                for city, cnt in sorted(counts.items())[:25]
            ]

        if field_name == 'search_text':
            seen = set()
            results = []
            for p in partners:
                candidates = [
                    (p.name, p.name),
                    (p.vat, f'{p.vat} — {p.name} (GSTIN)'),
                    (p.email, f'{p.email} — {p.name}'),
                    (p.mobile, f'{p.mobile} — {p.name} (Mobile)'),
                    (p.phone, f'{p.phone} — {p.name} (Phone)'),
                ]
                for val, label in candidates:
                    if not val:
                        continue
                    v = val.strip()
                    if v not in seen and (not q_lower or q_lower in v.lower() or q_lower in (p.name or '').lower()):
                        seen.add(v)
                        results.append({'value': v, 'label': label})
                        if len(results) >= 25:
                            return results
            return results
        return []
