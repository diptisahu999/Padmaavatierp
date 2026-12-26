/** @odoo-module **/

import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { usePopover } from "@web/core/popover/popover_hook";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";


export class SaleOrderProductsPopover extends Component {
    static template = "padmaavati_reports.SaleOrderProductsPopover";
    static props = {
        close: { type: Function },
        resId: { type: Number },
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            loading: true,
            error: false,
            orderName: "",
            partnerName: "",
            currencySymbol: "₹",
            lines: [],
        });

        onWillStart(async () => {
            await this.loadDetails();
        });
    }

    async loadDetails() {
        try {
            const data = await this.orm.call(
                "sale.order",
                "get_product_details_dropdown",
                [[this.props.resId]]
            );
            this.state.orderName = data.order_name || "";
            this.state.partnerName = data.partner_name || "";
            this.state.currencySymbol = data.currency_symbol || "₹";
            this.state.lines = data.lines || [];
        } catch (err) {
            console.error("Failed to load order product details:", err);
            this.state.error = true;
        } finally {
            this.state.loading = false;
        }
    }

    formatNum(val, decimals = 2) {
        return Number(val || 0).toLocaleString("en-IN", {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        });
    }

    get totals() {
        let orderQty = 0;
        let delivQty = 0;
        let balQty = 0;
        let weight = 0;
        let subtotal = 0;
        for (const l of this.state.lines) {
            orderQty += l.order_qty || 0;
            delivQty += l.delivered_qty || 0;
            balQty += l.balance_qty || 0;
            weight += l.total_weight || 0;
            subtotal += l.subtotal || 0;
        }
        return { orderQty, delivQty, balQty, weight, subtotal };
    }

    openProduct(tmplId) {
        if (!tmplId) {
            return;
        }
        this.props.close();
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "product.template",
            res_id: tmplId,
            views: [[false, "form"]],
            target: "current",
        });
    }
}


export class SaleOrderProductsDropdownField extends Component {
    static template = "padmaavati_reports.SaleOrderProductsDropdownField";
    static props = {
        ...standardFieldProps,
    };

    setup() {
        this.popover = usePopover(SaleOrderProductsPopover, {
            position: "bottom-start",
            closeOnClickAway: true,
            closeOnEscape: true,
            popoverClass: "padmaavati-products-popover shadow-lg border-0",
        });
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    onToggleDropdown(ev) {
        ev.stopPropagation();
        ev.preventDefault();
        if (!this.value || !this.props.record.resId) {
            return;
        }
        if (this.popover.isOpen) {
            this.popover.close();
        } else {
            this.popover.open(ev.currentTarget, {
                resId: this.props.record.resId,
            });
        }
    }
}

registry.category("fields").add("sale_order_products_dropdown", {
    component: SaleOrderProductsDropdownField,
    supportedTypes: ["char"],
});
