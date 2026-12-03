import json
import os

import requests


class Superset:
    def __init__(self):
        self.base_url = "http://127.0.0.1:8088/api/v1"
        self.session = requests.Session()
        login = self.call("POST", "security/login", {
            "username": os.environ["BI_ADMIN_USERNAME"],
            "password": os.environ["BI_ADMIN_PASSWORD"],
            "provider": "db",
        })
        self.session.headers["Authorization"] = f"Bearer {login['access_token']}"
        self.session.headers["X-CSRFToken"] = self.call("GET", "security/csrf_token/")["result"]
        self.session.headers["Referer"] = self.base_url

    def call(self, method, path, body=None, params=None):
        response = self.session.request(method, f"{self.base_url}/{path}", json=body,
                                        params=params, timeout=60)
        if not response.ok:
            message = response.text if not path.startswith(("database", "security")) else ""
            raise RuntimeError(f"{method} {path}: HTTP {response.status_code} {message}")
        return response.json()

    def find(self, resource, matches):
        page = 0
        while True:
            result = self.call("GET", f"{resource}/", params={"q": f"(page:{page},page_size:100)"})
            entry = next((item for item in result["result"] if matches(item)), None)
            if entry or (page + 1) * 100 >= result["count"]:
                return entry
            page += 1

    def database(self, name, uri):
        item = self.find("database", lambda row: row["database_name"] == name)
        body = {"database_name": name, "sqlalchemy_uri": uri}
        if item:
            self.call("PUT", f"database/{item['id']}", body)
            return item["id"]
        return self.call("POST", "database/", body)["id"]

    def dataset(self, database, schema, table):
        item = self.find("dataset", lambda row: row["table_name"] == table and row["schema"] == schema
                         and row["database"]["id"] == database)
        if item:
            return item["id"]
        return self.call("POST", "dataset/", {
            "database": database, "schema": schema, "table_name": table,
        })["id"]

    def chart(self, dashboard, dataset, title, columns, sort=None, pie=None):
        viz = "pie" if pie else "table"
        form = {"datasource": f"{dataset}__table", "viz_type": viz, "time_range": "No filter", "row_limit": 1000}
        if pie:
            group, metric = pie
            form.update(groupby=[group], metric={"expressionType": "SQL", "sqlExpression": f"SUM({metric})",
                                                 "label": "Пациенты", "optionName": "patient_count"},
                        show_labels=True, show_legend=True, donut=True)
        else:
            form.update(query_mode="raw", all_columns=columns)
            if sort:
                form["order_by_cols"] = [json.dumps(sort)]
        body = {"slice_name": title, "datasource_id": dataset, "datasource_type": "table",
                "viz_type": viz, "params": json.dumps(form), "dashboards": [dashboard]}
        row = self.find("chart", lambda item: item["slice_name"] == title)
        if row:
            self.call("PUT", f"chart/{row['id']}", body)
            return row["id"]
        return self.call("POST", "chart/", body)["id"]

    def dashboard(self, slug, title, charts):
        row = self.find("dashboard", lambda item: item["slug"] == slug)
        body = {"dashboard_title": title, "slug": slug, "published": True}
        dashboard = row["id"] if row else self.call("POST", "dashboard/", body)["id"]
        layout = {
            "DASHBOARD_VERSION_KEY": "v2",
            "ROOT_ID": {"id": "ROOT_ID", "type": "ROOT", "children": ["GRID_ID"]},
            "GRID_ID": {"id": "GRID_ID", "type": "GRID", "children": [], "parents": ["ROOT_ID"]},
        }
        for dataset, chart_title, columns, sort, pie in charts:
            chart_id = self.chart(dashboard, dataset, chart_title, columns, sort, pie)
            node, row_id = f"CHART-{chart_id}", f"ROW-{chart_id}"
            layout["GRID_ID"]["children"].append(row_id)
            parents = ["ROOT_ID", "GRID_ID"]
            layout[row_id] = {"id": row_id, "type": "ROW", "parents": parents, "children": [node],
                              "meta": {"background": "BACKGROUND_TRANSPARENT"}}
            layout[node] = {"id": node, "type": "CHART", "parents": [*parents, row_id], "children": [],
                            "meta": {"chartId": chart_id, "sliceName": chart_title, "width": 12, "height": 42}}
        body["position_json"] = json.dumps(layout)
        self.call("PUT", f"dashboard/{dashboard}", body)
        print(f"/superset/dashboard/{slug}/")


def main():
    superset = Superset()
    ch = superset.database("Ильфа ClickHouse BI", os.environ["BI_CLICKHOUSE_URI"])
    pg = superset.database("Ильфа CRM BI", os.environ["BI_CRM_POSTGRES_URI"])
    schema = os.environ.get("BI_CLICKHOUSE_SCHEMA", "ilfa_dwh")
    monthly = superset.dataset(ch, schema, "bi_clinic_monthly")
    rfm = superset.dataset(ch, schema, "bi_rfm_segments")
    funnel = superset.dataset(pg, "bi", "return_funnel")
    summary = superset.dataset(pg, "bi", "return_summary")
    superset.dashboard("ilfa-economics", "Ильфа · Экономика клиники", [
        (monthly, "Выручка, визиты и средний чек по месяцам",
         ["month", "visits", "paid_visits", "recorded_revenue", "avg_check"], ["month", False], None),
    ])
    superset.dashboard("ilfa-rfm", "Ильфа · RFM и LTV", [
        (rfm, "Пациенты по сегментам RFM", [], None, ("rfm_segment", "patients")),
        (rfm, "Давность, частота визитов и ценность по сегментам",
         ["rfm_segment", "patients", "avg_recency", "avg_frequency", "avg_ltv", "total_ltv"], ["patients", False], None),
    ])
    superset.dashboard("ilfa-return", "Ильфа · Возврат пациентов", [
        (funnel, "Этапы работы с офферами", ["stage_order", "stage", "records"], ["stage_order", True], None),
        (summary, "Конверсия в запись и ожидаемая выручка по записям",
         ["tasks", "booked", "booking_rate_pct", "expected_booked_revenue"], None, None),
    ])


if __name__ == "__main__":
    main()
