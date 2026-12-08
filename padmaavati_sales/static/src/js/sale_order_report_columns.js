/** @odoo-module **/

import { onMounted } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { SaleOrderLineListRenderer } from "@sale/js/sale_order_line_field/sale_order_line_field";

const STORAGE_KEY = "padmaavati_sales.sale_order_line_columns";
const SYNCED_SESSION_KEY = "padmaavati_sales.sale_order_line_columns.synced";

const SALE_REPORT_NAMES = new Set([
    "padmaavati_sales.report_padmaavati_saleorder",
    "padmaavati_sales.report_padmaavati_saleorder_proforma",
    "sale.report_saleorder",
    "sale.report_saleorder_pro_forma",
]);

patch(SaleOrderLineListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            this._syncReportOptionalColumns(false);
        });
    },

    async toggleOptionalField(fieldName) {
        await super.toggleOptionalField(...arguments);
        this._syncReportOptionalColumns(true);
    },

    toggleOptionalFieldGroup(groupId) {
        super.toggleOptionalFieldGroup(...arguments);
        this._syncReportOptionalColumns(true);
    },

    _getVisibleOptionalColumnsPayload() {
        const cols = {};
        for (const col of this.allColumns) {
            if (col.type !== "field" || !col.optional) {
                continue;
            }
            if (
                (col.name === "price_total" || col.name === "price_subtotal") &&
                this.evalColumnInvisible(col.column_invisible)
            ) {
                continue;
            }
            cols[col.name] = Boolean(this.optionalActiveFields[col.name]);
        }
        return cols;
    },

    _syncReportOptionalColumns(forceRpc) {
        if (this.props.list?.resModel !== "sale.order.line") {
            return;
        }
        const cols = this._getVisibleOptionalColumnsPayload();
        const serialized = JSON.stringify(cols);
        const previous = browser.localStorage.getItem(STORAGE_KEY);
        browser.localStorage.setItem(STORAGE_KEY, serialized);

        const alreadySynced = browser.sessionStorage.getItem(SYNCED_SESSION_KEY);
        if (forceRpc || previous !== serialized || !alreadySynced) {
            browser.sessionStorage.setItem(SYNCED_SESSION_KEY, serialized);
            this.orm.call("sale.order", "set_report_optional_columns", [cols]).catch(() => {});
        }
    },
});

registry.category("ir.actions.report handlers").add("padmaavati_sales_report_columns", async (action) => {
    if (action.model === "sale.order" || SALE_REPORT_NAMES.has(action.report_name)) {
        const raw = browser.localStorage.getItem(STORAGE_KEY);
        if (raw) {
            try {
                action.context = {
                    ...(action.context || {}),
                    sale_report_columns: JSON.parse(raw),
                };
            } catch {
                // Ignore malformed localStorage value
            }
        }
    }
    return false;
});
