from bs4 import BeautifulSoup
from datetime import datetime
from pytz import timezone

def apply_status_colors(html):
    """
    Applies color styling to status cells in an HTML table based on task/project status.

    - Completed → Grey
    - Ongoing + overdue → Red
    - Ongoing + <= 5 days remaining → Yellow
    - Ongoing + > 5 days remaining → Green
    """
    soup = BeautifulSoup(html, "html.parser")
    ist_now = datetime.now(timezone("Asia/Kolkata")).date()

    status_idx = -1
    end_idx = -1

    # Detect column indexes
    thead = soup.find("thead")
    if thead:
        headers = thead.find_all("th")
        for idx, th in enumerate(headers):
            txt = th.get_text(strip=True).lower()
            if "status" in txt:
                status_idx = idx
            if "end date" in txt:
                end_idx = idx

    if status_idx == -1 or end_idx == -1:
        return str(soup)  # No status or date column

    for row in soup.select("table tbody tr"):
        cells = row.find_all("td")
        if len(cells) <= max(status_idx, end_idx):
            continue

        status_cell = cells[status_idx]
        status = status_cell.get_text(strip=True).lower()
        end_text = cells[end_idx].get_text(strip=True)

        # Remove any existing styles first
        status_cell.attrs.pop("style", None)

        if status == "completed":
            status_cell["style"] = "background-color: grey; color: white;"
        elif status == "ongoing":
            try:
                end_date = datetime.strptime(end_text, "%Y-%m-%d").date()
                days_remaining = (end_date - ist_now).days

                if days_remaining < 0:
                    status_cell["style"] = "background-color: red; color: white;"
                elif days_remaining <= 5:
                    status_cell["style"] = "background-color: yellow; color: black;"
                else:
                    status_cell["style"] = "background-color: green; color: white;"
            except Exception as e:
                print("[DEBUG] Date parse failed:", e)

    return str(soup)
