# Step-by-step verification

Use a separate clone with an empty database for destructive or demo checks. Stop any other instance before launching a second one on the same ports.

1. **Launch.** In PowerShell 7 run `.\run.ps1`. Confirm the browser opens on 127.0.0.1:8501, the sidebar shows API connected and /health on port 8000 responds with the lending policy.
2. **Empty state.** On a fresh register, verify four zero counts. Click Add your first loan and check that Add Loan opens. Leave without saving.
3. **Demo data.** In a second terminal run `.\.venv\Scripts\python.exe seed.py`. Wait 12 seconds and reload. Expect 40 loans with all three statuses. Repeat without --append and confirm it refuses duplicates.
4. **Appearance.** Switch between light and dark in Streamlit settings. Narrow the window. Check the dated header, four readable cards, pills, tabs, sidebar and chart labels.
5. **Charts.** Compare the three counts with the donut tooltips. Check the leading title and bar chart against /stats. Open Insights and hover over daily issue counts. Confirm the activity log is present.
6. **Validation.** Try blank names, an ID containing spaces, a 41-character ID and a due date before issue. Confirm the UI or API rejects each. Check that a future issue date cannot be selected.
7. **Automatic dates.** Enter Asha Rao, Dune, ST-100 and BK-100. Choose today and Automatic. Check the suggested deadline is 14 days later under the default policy. Save and verify the toast, refreshed counts and row.
8. **Due soon.** Open that record, change its deadline to tomorrow and save. Check the upcoming panel. A deadline of today should still be Issued.
9. **Overdue and fees.** Set the issue date to 17 days ago and deadline to 3 days ago. Keep Automatic. Expect a red Overdue pill, 3 days and ₹6 under the default policy. Check the detail dialog too.
10. **Manual status.** Change the same loan to Issued. Confirm the blue badge and zero fee. Choose Overdue to force the red badge, then switch back to Automatic.
11. **Return.** Open the loan and select Mark as returned. Reopen it to verify a UTC timestamp, green badge and no outstanding fee. Total circulation should stay unchanged.
12. **Search and filters.** Search for Asha using a small spelling error, then search by ID. Combine a status and inclusive date range. Search for an impossible string and click Clear filters from the empty state.
13. **Sorting and pages.** Set five rows per page. Switch pages, reverse the order and try names, dates and fees. In /docs run GET /issues with limit 5 and offset 5. Check X-Total-Count against the unpaginated count.
14. **Downloads.** Filter to a status with more than five rows. Download CSV and compare its data row count with the full selection. Download Printable summary, open the HTML and use Print or Save as PDF. Check the totals.
15. **Bulk return.** Select two open loans on one page and mark them returned. Check both timestamps and totals.
16. **Recovery.** Select two rows, choose Delete selected and dismiss the confirmation. Verify no change. Repeat and confirm. Clear filters, open Recently deleted and restore one loan, then restore the other via selection. Confirm both IDs survive.
17. **Audit.** Open Insights and check create, update, return, delete and restore entries with matching IDs and UTC times. Change Event page to view older entries.
18. **Persistence and policy.** Stop both services. Set `$env:LOAN_DAYS="21"` and `$env:DAILY_FEE="1.50"`, restart and verify the new default period, existing deadlines and revised estimates. Remove the overrides in a fresh terminal to restore defaults.
19. **Offline recovery.** Use the two-terminal setup from the README. Stop only FastAPI and refresh Streamlit. Check the offline indicator and Retry control. Restart FastAPI and click Retry.
20. **Migration and regression.** Run `.\.venv\Scripts\python.exe -m unittest -v`. Expect 22 passing tests, including repeated reads of a migrated temporary legacy table, invalid inputs, CSV escaping and rollback of a partially invalid bulk request. No live database is needed.
