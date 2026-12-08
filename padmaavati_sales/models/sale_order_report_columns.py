# -*- coding: utf-8 -*-
import json
from markupsafe import Markup
from odoo import models, api

REPORT_COLUMN_PARAM_PREFIX = 'padmaavati_sales.so_line_cols.'
GLOBAL_REPORT_COLUMN_PARAM = 'padmaavati_sales.so_line_cols.global'

DEFAULT_REPORT_LINE_COLUMNS = {
    'product_id': False,
    'product_image': True,
    'product_template_id': True,
    'sap_code': True,
    'part_number': True,
    'hsn_code': True,
    'name': True,
    'weight_per_nos': True,
    'total_weight': True,
    'qty_delivered': True,
    'qty_invoiced': True,
    'product_uom_id': True,
    'customer_lead': False,
    'tax_ids': True,
    'discount': True,
    'price_total': False,
    'price_subtotal': False,
}


class SaleOrderReportColumns(models.Model):
    _inherit = 'sale.order'

    @api.model
    def get_report_optional_columns(self):
        """Return globally shared Order Lines optional column visibility flags."""
        icp = self.env['ir.config_parameter'].sudo()
        raw = icp.get_param(GLOBAL_REPORT_COLUMN_PARAM)
        if not raw:
            raw = icp.get_param(f'{REPORT_COLUMN_PARAM_PREFIX}{self.env.uid}')
        if not raw:
            return {}
        try:
            saved = json.loads(raw)
            if isinstance(saved, dict):
                return {str(key): bool(val) for key, val in saved.items()}
        except (ValueError, TypeError):
            pass
        return {}

    @api.model
    def set_report_optional_columns(self, columns):
        """Persist Order Lines optional columns globally across all PCs and PDF reports."""
        if not isinstance(columns, dict):
            return False
        cleaned = {
            str(key): bool(val)
            for key, val in columns.items()
        }
        payload = json.dumps(cleaned)
        icp = self.env['ir.config_parameter'].sudo()
        icp.set_param(GLOBAL_REPORT_COLUMN_PARAM, payload)
        icp.set_param(f'{REPORT_COLUMN_PARAM_PREFIX}{self.env.uid}', payload)
        return True

    def _get_report_selected_columns(self):
        """Return active Order Lines column flags from report context or shared server preference."""
        self.ensure_one()
        cols = dict(DEFAULT_REPORT_LINE_COLUMNS)

        ctx_cols = self.env.context.get('sale_report_columns')
        if isinstance(ctx_cols, dict):
            for key, val in ctx_cols.items():
                if key in cols:
                    cols[key] = bool(val)
            return cols

        icp = self.env['ir.config_parameter'].sudo()
        raw = icp.get_param(GLOBAL_REPORT_COLUMN_PARAM)
        if not raw:
            raw = icp.get_param(f'{REPORT_COLUMN_PARAM_PREFIX}{self.env.uid}')
        if not raw and self.user_id:
            raw = icp.get_param(f'{REPORT_COLUMN_PARAM_PREFIX}{self.user_id.id}')
        if raw:
            try:
                saved = json.loads(raw)
                if isinstance(saved, dict):
                    for key, val in saved.items():
                        if key in cols:
                            cols[key] = bool(val)
            except (ValueError, TypeError):
                pass
        return cols

    def _get_report_line_columns(self, is_proforma=False):
        """Build ordered list of visible report line columns with normalized percentage widths."""
        self.ensure_one()
        cols = self._get_report_selected_columns()

        show_variant = bool(cols.get('product_id'))
        show_product = bool(cols.get('product_template_id')) or show_variant
        show_description = bool(cols.get('name'))
        is_confirmed_sale = self.state == 'sale' and not is_proforma

        definitions = [
            {
                'key': 'sr_no',
                'visible': True,
                'label_html': Markup('Sr.<br/>No.'),
                'align': 'center',
                'weight': 4.0,
            },
            {
                'key': 'sap_code',
                'visible': bool(cols.get('sap_code')),
                'label_html': Markup('SAP<br/>Code'),
                'align': 'center',
                'weight': 7.0,
            },
            {
                'key': 'product_image',
                'visible': bool(cols.get('product_image')),
                'label_html': Markup('Item<br/>Image'),
                'align': 'center',
                'weight': 7.0,
            },
            {
                'key': 'item_name',
                'visible': show_product or show_description,
                'label_html': Markup('Item Name') if show_product else Markup('Description'),
                'align': 'left',
                'weight': 20.0,
                'show_product': show_product,
                'show_variant': show_variant,
                'show_description': show_description,
            },
            {
                'key': 'hsn_code',
                'visible': bool(cols.get('hsn_code')),
                'label_html': Markup('HSN<br/>Code'),
                'align': 'center',
                'weight': 8.0,
            },
            {
                'key': 'part_number',
                'visible': bool(cols.get('part_number')),
                'label_html': Markup('Part No.'),
                'align': 'center',
                'weight': 8.0,
            },
            {
                'key': 'qty',
                'visible': True,
                'label_html': Markup('Qty'),
                'align': 'center',
                'weight': 5.0,
            },
            {
                'key': 'qty_delivered',
                'visible': is_confirmed_sale and bool(cols.get('qty_delivered')),
                'label_html': Markup('Deliv-<br/>ered'),
                'align': 'center',
                'weight': 5.0,
            },
            {
                'key': 'qty_invoiced',
                'visible': is_confirmed_sale and bool(cols.get('qty_invoiced')),
                'label_html': Markup('Invoiced'),
                'align': 'center',
                'weight': 5.0,
            },
            {
                'key': 'product_uom_id',
                'visible': bool(cols.get('product_uom_id')),
                'label_html': Markup('Unit'),
                'align': 'center',
                'weight': 5.0,
            },
            {
                'key': 'customer_lead',
                'visible': bool(cols.get('customer_lead')),
                'label_html': Markup('Lead<br/>Time'),
                'align': 'center',
                'weight': 6.0,
            },
            {
                'key': 'price_unit',
                'visible': True,
                'label_html': Markup('Rate (Rs.)'),
                'align': 'right',
                'weight': 8.0,
            },
            {
                'key': 'discount',
                'visible': bool(cols.get('discount')),
                'label_html': Markup('Dis-<br/>count'),
                'align': 'center',
                'weight': 6.0,
            },
            {
                'key': 'weight_per_nos',
                'visible': bool(cols.get('weight_per_nos')),
                'label_html': Markup('Item<br/>Wt.'),
                'align': 'right',
                'weight': 6.0,
            },
            {
                'key': 'total_weight',
                'visible': bool(cols.get('total_weight')),
                'label_html': Markup('Total<br/>Wt.'),
                'align': 'right',
                'weight': 6.0,
            },
            {
                'key': 'tax_ids',
                'visible': bool(cols.get('tax_ids')),
                'label_html': Markup('GST'),
                'align': 'center',
                'weight': 5.0,
            },
            {
                'key': 'tax_incl',
                'visible': self.company_price_include == 'tax_excluded' and bool(cols.get('price_total')),
                'label_html': Markup('Tax<br/>Incl.'),
                'align': 'right',
                'weight': 8.0,
            },
            {
                'key': 'tax_excl',
                'visible': self.company_price_include == 'tax_included' and bool(cols.get('price_subtotal')),
                'label_html': Markup('Tax<br/>Excl.'),
                'align': 'right',
                'weight': 8.0,
            },
            {
                'key': 'line_total',
                'visible': True,
                'label_html': Markup('Total (Rs.)'),
                'align': 'right',
                'weight': 9.0,
            },
        ]

        active_cols = [col for col in definitions if col['visible']]
        total_weight = sum(col['weight'] for col in active_cols) or 1.0
        for col in active_cols:
            col['width'] = round((col['weight'] / total_weight) * 100.0, 2)
        return active_cols
