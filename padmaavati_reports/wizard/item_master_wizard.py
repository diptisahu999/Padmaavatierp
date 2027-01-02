# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.addons.padmaavati_sales.models.sale_order import format_inr


class ItemMasterWizard(models.TransientModel):
    _name = 'padmaavati.item.master.wizard'
    _description = 'Item Master Report (with Photos) Wizard'

    categ_id = fields.Many2one('product.category', string='Item Group / Category')
    allowed_product_tmpl_ids = fields.Many2many(
        'product.template',
        compute='_compute_allowed_product_tmpl_ids',
    )
    product_tmpl_id = fields.Many2one(
        'product.template',
        string='Item / Product',
        help='Type A-Z to search and select a specific item',
    )
    allowed_partner_ids = fields.Many2many(
        'res.partner',
        compute='_compute_allowed_partner_ids',
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Party / Customer',
        help='Shows only parties linked via purchases or sales to the selected item/category',
    )
    hsn_code = fields.Char(string='HSN Code')
    date_from = fields.Date(string='Date From')
    date_to = fields.Date(string='Date To')
    include_photo = fields.Boolean(string='Include Item Photos', default=True)
    search_text = fields.Char(string='Search (Item Name / Code / SAP / Part No.)')

    @api.depends('categ_id', 'partner_id')
    def _compute_allowed_product_tmpl_ids(self):
        Partner = self.env['res.partner']
        for rec in self:
            dom = [('active', '=', True)]
            if rec.categ_id:
                dom.append(('categ_id', 'child_of', rec.categ_id.id))
            if rec.partner_id:
                _, tmpl_ids = Partner._get_party_product_ids(
                    partner=rec.partner_id,
                    party_type='all',
                )
                dom.append(('id', 'in', tmpl_ids))
            rec.allowed_product_tmpl_ids = self.env['product.template'].search(dom, order='name asc')

    @api.depends('categ_id', 'product_tmpl_id')
    def _compute_allowed_partner_ids(self):
        Partner = self.env['res.partner']
        for rec in self:
            partner_ids = Partner._get_item_party_ids(
                product_tmpl=rec.product_tmpl_id,
                categ=rec.categ_id,
            )
            rec.allowed_partner_ids = Partner.browse(partner_ids)

    @api.onchange('categ_id')
    def _onchange_categ_id(self):
        if self.product_tmpl_id and self.product_tmpl_id not in self.allowed_product_tmpl_ids:
            self.product_tmpl_id = False
        if self.partner_id and self.partner_id not in self.allowed_partner_ids:
            self.partner_id = False

    @api.onchange('product_tmpl_id')
    def _onchange_product_tmpl_id(self):
        if self.partner_id and self.partner_id not in self.allowed_partner_ids:
            self.partner_id = False

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.product_tmpl_id and self.product_tmpl_id not in self.allowed_product_tmpl_ids:
            self.product_tmpl_id = False

    def _get_domain(self):
        self.ensure_one()
        domain = [('active', '=', True)]
        if self.categ_id:
            domain.append(('categ_id', 'child_of', self.categ_id.id))
        if self.product_tmpl_id:
            domain.append(('id', '=', self.product_tmpl_id.id))
        if self.partner_id:
            _, tmpl_ids = self.env['res.partner']._get_party_product_ids(
                partner=self.partner_id,
                party_type='all',
            )
            domain.append(('id', 'in', tmpl_ids))
        if self.date_from:
            domain.append(('create_date', '>=', f'{self.date_from} 00:00:00'))
        if self.date_to:
            domain.append(('create_date', '<=', f'{self.date_to} 23:59:59'))
        if self.hsn_code:
            h = self.hsn_code.strip()
            if 'l10n_in_hsn_code' in self.env['product.template']._fields:
                domain += ['|', ('hsn_code', 'ilike', h), ('l10n_in_hsn_code', 'ilike', h)]
            else:
                domain.append(('hsn_code', 'ilike', h))
        if self.search_text:
            s = self.search_text.strip()
            domain += [
                '|', '|', '|', '|',
                ('name', 'ilike', s),
                ('default_code', 'ilike', s),
                ('sap_code', 'ilike', s),
                ('part_number', 'ilike', s),
                ('hsn_code', 'ilike', s),
            ]
        return domain

    def get_report_data(self):
        self.ensure_one()
        products = self.env['product.template'].search(self._get_domain(), order='categ_id asc, name asc')
        rows = []
        for idx, p in enumerate(products, 1):
            gst_rate = sum(p.taxes_id.mapped('amount')) if p.taxes_id else 0.0
            item_code = p.sap_code or p.default_code or p.part_number or '-'
            hsn = p.hsn_code or (p.l10n_in_hsn_code if 'l10n_in_hsn_code' in p._fields else '') or '-'
            img_b64 = p.image_128 or p.image_1920

            rows.append({
                'sr_no': idx,
                'product_id': p.id,
                'item_code': item_code,
                'default_code': p.default_code or '-',
                'sap_code': p.sap_code or '-',
                'part_number': p.part_number or '-',
                'name': p.name or '-',
                'description': p.description_sale or p.description or '-',
                'category': p.categ_id.complete_name if p.categ_id else '-',
                'hsn_code': hsn,
                'gst_rate': f'{gst_rate:g}%' if gst_rate > 0 else '0%',
                'uom': p.uom_id.name if p.uom_id else 'Units',
                'list_price_fmt': format_inr(p.list_price),
                'image_b64': img_b64 if self.include_photo else False,
            })

        return {
            'rows': rows,
            'total_items': len(rows),
            'include_photo': self.include_photo,
        }

    def action_view_records(self):
        self.ensure_one()
        list_view = self.env.ref('padmaavati_reports.view_item_master_product_list')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Item Master',
            'res_model': 'product.template',
            'view_mode': 'list,kanban,form',
            'views': [(list_view.id, 'list'), (False, 'kanban'), (False, 'form')],
            'domain': self._get_domain(),
            'target': 'current',
        }

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('padmaavati_reports.action_report_item_master').report_action(self)

    def action_export_excel(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/padmaavati_reports/excel/item/{self.id}',
            'target': 'self',
        }

    @api.model
    def get_filter_suggestions(self, field_name, query='', wizard_vals=None):
        """Return live dropdown suggestions for HSN Code and Search text filters."""
        wizard_vals = wizard_vals or {}
        q = (query or '').strip()
        q_lower = q.lower()
        dom = [('active', '=', True)]
        if wizard_vals.get('categ_id'):
            dom.append(('categ_id', 'child_of', int(wizard_vals['categ_id'])))
        if wizard_vals.get('product_tmpl_id'):
            dom.append(('id', '=', int(wizard_vals['product_tmpl_id'])))
        if wizard_vals.get('partner_id'):
            partner = self.env['res.partner'].browse(int(wizard_vals['partner_id']))
            _, tmpl_ids = self.env['res.partner']._get_party_product_ids(partner=partner, party_type='all')
            dom.append(('id', 'in', tmpl_ids))

        products = self.env['product.template'].search(dom, order='name asc')
        has_l10n_hsn = 'l10n_in_hsn_code' in self.env['product.template']._fields

        if field_name == 'hsn_code':
            counts = {}
            for p in products:
                for code in filter(None, [p.hsn_code, p.l10n_in_hsn_code if has_l10n_hsn else False]):
                    code_str = code.strip()
                    if not q_lower or q_lower in code_str.lower():
                        counts[code_str] = counts.get(code_str, 0) + 1
            return [
                {'value': code, 'label': f'{code} ({cnt} item{"s" if cnt > 1 else ""})'}
                for code, cnt in sorted(counts.items())[:25]
            ]

        if field_name == 'search_text':
            seen = set()
            results = []
            for p in products:
                candidates = [
                    (p.name, p.name),
                    (p.sap_code, f'{p.sap_code} — {p.name} (SAP)'),
                    (p.default_code, f'{p.default_code} — {p.name} (Ref)'),
                    (p.part_number, f'{p.part_number} — {p.name} (Part No.)'),
                    (p.hsn_code, f'{p.hsn_code} — {p.name} (HSN)'),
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
