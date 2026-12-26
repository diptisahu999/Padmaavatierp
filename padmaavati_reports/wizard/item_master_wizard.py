# -*- coding: utf-8 -*-
from odoo import models, fields
from odoo.addons.padmaavati_sales.models.sale_order import format_inr


class ItemMasterWizard(models.TransientModel):
    _name = 'padmaavati.item.master.wizard'
    _description = 'Item Master Report (with Photos) Wizard'

    categ_id = fields.Many2one('product.category', string='Item Group / Category')
    hsn_code = fields.Char(string='HSN Code')
    include_photo = fields.Boolean(string='Include Item Photos', default=True)
    search_text = fields.Char(string='Search (Item Name / Code / SAP / Part No.)')

    def _get_domain(self):
        self.ensure_one()
        domain = [('active', '=', True)]
        if self.categ_id:
            domain.append(('categ_id', 'child_of', self.categ_id.id))
        if self.hsn_code:
            h = self.hsn_code.strip()
            domain += ['|', ('hsn_code', 'ilike', h), ('l10n_in_hsn_code', 'ilike', h)]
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
