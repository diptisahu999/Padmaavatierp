/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { AutoComplete } from "@web/core/autocomplete/autocomplete";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

function extractFieldVal(val) {
    if (!val) {
        return false;
    }
    if (typeof val === "object") {
        if (typeof val.toISODate === "function") {
            return val.toISODate();
        }
        if ("id" in val) {
            return val.id || false;
        }
        if (Array.isArray(val)) {
            return val[0] || false;
        }
    }
    return val;
}

export class PadmaavatiAutocompleteCharField extends Component {
    static template = "padmaavati_reports.PadmaavatiAutocompleteCharField";
    static components = { AutoComplete };
    static props = {
        ...standardFieldProps,
        placeholder: { type: String, optional: true },
    };

    setup() {
        this.orm = useService("orm");
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    getContextPayload() {
        const data = this.props.record.data || {};
        const payload = {};
        for (const [k, v] of Object.entries(data)) {
            if (k !== this.props.name && !k.startsWith("allowed_")) {
                payload[k] = extractFieldVal(v);
            }
        }
        return payload;
    }

    get sources() {
        return [
            {
                placeholder: "Searching...",
                options: async (request) => {
                    try {
                        const items = await this.orm.call(
                            this.props.record.resModel,
                            "get_filter_suggestions",
                            [this.props.name, request || "", this.getContextPayload()]
                        );
                        if (!items || !items.length) {
                            return [{ label: "No matching records", cssClass: "text-muted fst-italic" }];
                        }
                        return items.map((item) => ({
                            label: item.label || item.value,
                            onSelect: () => {
                                this.props.record.update({ [this.props.name]: item.value });
                            },
                        }));
                    } catch (err) {
                        console.warn("Filter autocomplete error:", err);
                        return [];
                    }
                },
            },
        ];
    }

    onChange({ inputValue, isOptionSelected }) {
        if (!isOptionSelected) {
            this.props.record.update({ [this.props.name]: inputValue || "" });
        }
    }

    onBlur({ inputValue }) {
        const current = this.value;
        if ((inputValue || "") !== current) {
            this.props.record.update({ [this.props.name]: inputValue || "" });
        }
    }
}

registry.category("fields").add("padmaavati_autocomplete_char", {
    component: PadmaavatiAutocompleteCharField,
    supportedTypes: ["char"],
    extractProps: ({ attrs }) => ({
        placeholder: attrs.placeholder || "",
    }),
});
