/** @odoo-module **/

import { onWillStart, onWillUpdateProps, onWillUnmount } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { SaleOrderLineListRenderer } from "@sale/js/sale_order_line_field/sale_order_line_field";

const STORAGE_KEY = "padmaavati_sales.sale_order_line_columns";

patch(SaleOrderLineListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        this._onWindowFocus = () => {
            this._loadSharedOptionalColumns(this.props.list, true);
        };
        this._onVisibilityChange = () => {
            if (document.visibilityState === "visible") {
                this._loadSharedOptionalColumns(this.props.list, true);
            }
        };
        window.addEventListener("focus", this._onWindowFocus);
        document.addEventListener("visibilitychange", this._onVisibilityChange);
        onWillStart(async () => {
            await this._loadSharedOptionalColumns(this.props.list, false);
        });
        onWillUpdateProps(async (nextProps) => {
            await this._loadSharedOptionalColumns(nextProps.list, false);
        });
        onWillUnmount(() => {
            window.removeEventListener("focus", this._onWindowFocus);
            document.removeEventListener("visibilitychange", this._onVisibilityChange);
        });
    },

    _getOrmService() {
        return this.orm || this.env.services.orm;
    },

    async toggleOptionalField(fieldName) {
        await super.toggleOptionalField(...arguments);
        await this._syncReportOptionalColumns(true);
    },

    async toggleOptionalFieldGroup(groupId) {
        await super.toggleOptionalFieldGroup(...arguments);
        await this._syncReportOptionalColumns(true);
    },

    _applyOptionalColumns(serverCols, listModel, triggerRender) {
        if (!serverCols || typeof serverCols !== "object") {
            return;
        }
        let changed = false;
        for (const col of this.allColumns) {
            if (col.type !== "field" || !col.optional) {
                continue;
            }
            if (Object.prototype.hasOwnProperty.call(serverCols, col.name)) {
                const nextVal = Boolean(serverCols[col.name]);
                if (Boolean(this.optionalActiveFields[col.name]) !== nextVal) {
                    this.optionalActiveFields[col.name] = nextVal;
                    changed = true;
                }
            }
        }
        if (changed) {
            if (this.keyOptionalFields) {
                const activeNames = this.allColumns
                    .filter((col) => col.type === "field" && col.optional && this.optionalActiveFields[col.name])
                    .map((col) => col.name);
                browser.localStorage.setItem(this.keyOptionalFields, activeNames.join(","));
            }
            if (this.state && "columns" in this.state && typeof this.getActiveColumns === "function") {
                this.state.columns = this.getActiveColumns(listModel || this.props.list);
            }
            if (triggerRender) {
                this.render();
            }
        }
    },

    async _loadSharedOptionalColumns(listModel, triggerRender = false) {
        const targetList = listModel || this.props.list;
        if (targetList?.resModel !== "sale.order.line") {
            return;
        }
        try {
            const orm = this._getOrmService();
            const serverCols = await orm.call("sale.order", "get_report_optional_columns", []);
            if (serverCols && Object.keys(serverCols).length > 0) {
                this._applyOptionalColumns(serverCols, targetList, triggerRender);
                browser.localStorage.setItem(
                    STORAGE_KEY,
                    JSON.stringify(this._getVisibleOptionalColumnsPayload())
                );
            } else {
                await this._syncReportOptionalColumns(true);
            }
        } catch (err) {
            console.warn("Failed to load shared Order Lines columns:", err);
        }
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

    async _syncReportOptionalColumns(forceRpc) {
        if (this.props.list?.resModel !== "sale.order.line") {
            return;
        }
        const cols = this._getVisibleOptionalColumnsPayload();
        const serialized = JSON.stringify(cols);
        const previous = browser.localStorage.getItem(STORAGE_KEY);
        browser.localStorage.setItem(STORAGE_KEY, serialized);

        if (forceRpc || previous !== serialized) {
            await this._getOrmService().call("sale.order", "set_report_optional_columns", [cols]).catch(() => {});
        }
    },
});
