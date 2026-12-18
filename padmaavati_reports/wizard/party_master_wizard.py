# -*- coding: utf-8 -*-
from odoo import models, fields


class PartyMasterWizard(models.TransientModel):
    _name = 'padmaavati.party.master.wizard'
    _description = 'Party Master Report Wizard'

    party_type = fields.Selection([
        ('all', 'All Parties (Customers & Vendors)'),
        ('customer', 'Customers Only'),
        ('supplier', 'Vendors / Suppliers Only'),
    ], string='Party Type', default='customer', required=True)
    state_id = fields.Many2one('res.country.state', string='State')
    city = fields.Char(string='City')
    search_text = fields.Char(string='Search (Name / GSTIN / Email / Phone)')

    def _get_domain(self):
        self.ensure_one()
        domain = [('active', '=', True), ('parent_id', '=', False)]
        if self.party_type == 'customer':
            domain.append(('customer_rank', '>', 0))
        elif self.party_type == 'supplier':
            domain.append(('supplier_rank', '>', 0))
        else:
            domain += ['|', ('customer_rank', '>', 0), ('supplier_rank', '>', 0)]

        if self.state_id:
            domain.append(('state_id', '=', self.state_id.id))
        if self.city:
            domain.append(('city', 'ilike', self.city.strip()))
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
            state_code = (p.state_id.l10n_in_tin or p.state_id.code) if p.state_id else '-'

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
        return {
            'type': 'ir.actions.act_window',
            'name': 'Party Master',
            'res_model': 'res.partner',
            'view_mode': 'list,form',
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
