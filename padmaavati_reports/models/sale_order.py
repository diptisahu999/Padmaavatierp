# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.tools.image import image_data_uri


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    product_summary = fields.Char(
        string='Products',
        compute='_compute_order_line_summary',
        store=True,
    )
    first_product_image = fields.Image(
        string='Image',
        compute='_compute_first_product_image',
    )
    total_qty = fields.Float(
        string='Quantity',
        compute='_compute_order_line_summary',
        store=True,
        digits='Product Unit',
    )
    total_delivered_qty = fields.Float(
        string='Delivered Qty',
        compute='_compute_order_line_summary',
        store=True,
        digits='Product Unit',
    )
    total_balance_qty = fields.Float(
        string='Balance Qty',
        compute='_compute_order_line_summary',
        store=True,
        digits='Product Unit',
    )

    @api.depends(
        'order_line.display_type',
        'order_line.product_id',
        'order_line.product_id.name',
        'order_line.name',
        'order_line.product_uom_qty',
        'order_line.qty_delivered',
    )
    def _compute_order_line_summary(self):
        for order in self:
            lines = order.order_line.filtered(lambda l: not l.display_type)
            names = []
            seen = set()
            qty_sum = 0.0
            deliv_sum = 0.0
            for line in lines:
                name = line.product_id.name or (line.name.splitlines()[0] if line.name else '')
                if name and name not in seen:
                    seen.add(name)
                    names.append(name)
                qty_sum += float(line.product_uom_qty or 0.0)
                deliv_sum += float(line.qty_delivered or 0.0)
            order.product_summary = ', '.join(names)
            order.total_qty = qty_sum
            order.total_delivered_qty = deliv_sum
            order.total_balance_qty = max(0.0, qty_sum - deliv_sum)

    @api.depends('order_line.display_type', 'order_line.product_id.image_128')
    def _compute_first_product_image(self):
        for order in self:
            img = False
            for line in order.order_line:
                if not line.display_type and line.product_id and line.product_id.image_128:
                    img = line.product_id.image_128
                    break
            order.first_product_image = img

    def get_product_details_dropdown(self):
        """Return live product and order-line details for the list-view dropdown popover."""
        self.ensure_one()
        lines = self.order_line.filtered(lambda l: not l.display_type)
        currency = self.currency_id or self.env.company.currency_id
        symbol = currency.symbol or '₹'
        result = []
        for idx, line in enumerate(lines, 1):
            prod = line.product_id
            tmpl = prod.product_tmpl_id if prod else line.product_template_id
            ord_qty = float(line.product_uom_qty or 0.0)
            deliv_qty = float(line.qty_delivered or 0.0)
            bal_qty = max(0.0, ord_qty - deliv_qty)
            avail_qty = float(prod.qty_available or 0.0) if prod else 0.0
            forecast_qty = float(prod.virtual_available or 0.0) if prod else 0.0
            cost = float(prod.standard_price or 0.0) if prod else 0.0
            unit_price = float(line.price_unit or 0.0)
            subtotal = float(line.price_subtotal or 0.0)
            wt_per_nos = float(line.weight_per_nos or 0.0)
            total_wt = float(line.total_weight or 0.0)

            img_uri = False
            try:
                raw_img = (prod.image_128 if prod else False) or (tmpl.image_128 if tmpl else False)
                if raw_img:
                    img_uri = image_data_uri(raw_img)
            except Exception:
                img_uri = False

            result.append({
                'sr': idx,
                'product_tmpl_id': tmpl.id if tmpl else False,
                'name': prod.display_name or (line.name.splitlines()[0] if line.name else '-'),
                'sap_code': line.sap_code or (prod.sap_code if prod else '') or '-',
                'part_number': line.part_number or (prod.part_number if prod else '') or '-',
                'hsn_code': line.hsn_code or (prod.hsn_code if prod else '') or '-',
                'uom': line.product_uom_id.name if line.product_uom_id else 'Units',
                'order_qty': ord_qty,
                'delivered_qty': deliv_qty,
                'balance_qty': bal_qty,
                'qty_available': avail_qty,
                'virtual_available': forecast_qty,
                'cost': cost,
                'unit_price': unit_price,
                'subtotal': subtotal,
                'weight_per_nos': wt_per_nos,
                'total_weight': total_wt,
                'image_uri': img_uri,
            })

        return {
            'order_name': self.name,
            'partner_name': self.partner_id.name or '',
            'currency_symbol': symbol,
            'lines': result,
        }
