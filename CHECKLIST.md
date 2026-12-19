# Library Book Issue Tracker · Final manual checks

Use a disposable clone for writes and restore tests. Stop any other demo launcher before using the same ports. Never replace a working database with sample data. Record the date, commit and observed results during your assessment.

## Startup and baseline

1. [ ] In PowerShell 7 run `.\run.ps1 -Demo`. Confirm the browser opens on 127.0.0.1:8502 and the sidebar identifies the demo. Check [API health](http://127.0.0.1:8001/health) for 14 days, ₹2 per late day and three active loans.
2. [ ] Check the fresh dataset against [the walkthrough](README.md#five-minute-demonstration). Expect 44 books, eight genres, 20 students, five departments and 68 loans. On seed day expect 12 Issued, 48 Returned and 8 Overdue with ₹144 owed.
3. [ ] Run `.\.venv\Scripts\python.exe seed.py --demo` again. Expect no changes. Launch the working desk separately with `.\run.ps1` and verify it uses 8501 and 8000. Perform remaining writes only in the disposable demo.
4. [ ] In Database Explorer, expand Backup and restore, prepare a backup and download it. Keep this baseline for the final restore check.
5. [ ] Toggle light and dark themes and narrow the browser. Check the date, navigation, sidebar, counters, colored badges and readable chart labels.

## Dashboard, search and analytics

6. [ ] Compare Dashboard totals with GET /stats. Check the weekly spotlight, tied leaders, top readers, three-day panel, overdue days and amounts. Expand Reminders and copy a due-tomorrow or overdue message without sending it.
7. [ ] Use global search to open a title, a student and a loan. Search for a slight misspelling. Try a nonexistent name and clear it.
8. [ ] Combine status and issue dates. Save a named filter, clear it and reapply it. Check that Dashboard, Register and Insights agree. Clear filters before continuing.
9. [ ] In Insights switch between day and week. Check the area chart, status donut, five leading titles, genre and department bars, weekday heatmap, overdue percentage, average duration and never-borrowed count. Open the printable summary and inspect print preview.

## Catalog and students

10. [ ] In Catalog filter by category and turn on Available only. Confirm Dune disappears when no copies are free. Clear the filters. Open Dune and review its history. Download and scan the QR label. It should encode DEMO-B001.
11. [ ] Add a temporary book with two copies, edit the author and reduce the stock to one. Try an invalid ISBN and duplicate ID. Confirm validation. Remove the unreferenced test book.
12. [ ] Save the following CSV as UTF-8. Validate the file and check that preview alone adds no rows. Change a quantity to -1 and confirm the error. Fix it, import once, then repeat to verify that duplicate IDs are rejected without partial imports.

```csv
book_id,title,author,category,total_copies
CHECK-01,Field Notes,A Patel,Science,2
CHECK-02,Design Practice,T Roy,Design,1
```

13. [ ] Add a temporary student with a department and study year. Try malformed contact details, correct them and save. Edit the student, search for their ID and remove the unused profile.
14. [ ] Open Tara Jain's profile and check current loans, history, total fines and unpaid amounts. Confirm Issue a book preselects Tara. From a book card, verify Issue this book preselects the title.

## Circulation and inventory

15. [ ] Reserve Dune for Tara Jain and then a second eligible reader. Confirm a duplicate reservation fails. Try renewing a Dune loan while readers are waiting. The API should refuse.
16. [ ] Return one active Dune loan. Confirm Tara is ready and a different reader cannot skip the queue. Issue the reserved copy to Tara. Check that her reservation disappears. Cancel the remaining hold.
17. [ ] In Add Loan enter `Asha - Field Notes` in Quick issue. Review the selection and save. Try an ambiguous name, blank selection and future date. Check that invalid input cannot create a loan.
18. [ ] Issue a second copy of Field Notes to Asha. Check the duplicate-title warning. Try one more loan after reaching the active limit. Confirm the stock and active-loan restrictions prevent invalid checkouts.
19. [ ] Edit a loan to an issue date 17 days ago with the default deadline. Expect three overdue days and ₹6. Switch to manual Issued, verify the override and restore Automatic. Test a deadline of today.
20. [ ] On a loan without reservations, renew twice and confirm each deadline advances by 14 days. Verify a third renewal is unavailable. Return the book and check the timestamp and stock. Confirm repeated return does not increase stock again.
21. [ ] Return an overdue loan. Verify its late fee remains recorded. Open Details, mark the fine paid and save. Check that the outstanding balance falls by that amount.
22. [ ] Report an active copy Lost with a ₹450 replacement estimate. Change it to Damaged. Verify dashboard and history indicators and blocked return, renewal and deletion. Mark it recovered or repaired. Return it and verify only one copy becomes available.
23. [ ] Sort the Register in both directions, change page size and advance a page. Export a filtered register with more rows than one page. Compare CSV rows with X-Total-Count from GET /issues using the same filters.
24. [ ] Select two active loans and mark them returned. Select two rows for deletion. Review names and titles, dismiss the dialog, then confirm on a second attempt. Inspect Recently deleted and restore one individually and another through bulk restore. Check unchanged IDs.
25. [ ] Try removing a student or title with existing history. Expect a conflict. Verify create, update, renewal, stock, return, delete, restore and reservation events in Activity Log. Open event details and advance a page.

## Database and recovery

26. [ ] Explore books, students, issues, audit_log and reservations. Check counts and column metadata. Hide a column, filter two columns, sort and paginate. Download the full table CSV and compare against the unfiltered count.
27. [ ] Run the example SELECT queries. Set a two-row limit. Try `PRAGMA user_version` and `SELECT 1; SELECT 2`. Expect clear errors. Leave destructive-statement rejection checks to the isolated automated suite.
28. [ ] In Viewer mode confirm that loan and catalog mutations are unavailable. For PIN mode, stop the demo, set LIBRARY_PIN in the launcher environment and restart. Check an incorrect PIN, the correct PIN and switching back to Viewer. Remove the setting after testing.
29. [ ] Restore only the disposable demo baseline from step 4. First try an invalid file and confirm data is unchanged. Review the confirmation and restore the valid snapshot. Check the 68 loans, stock counts and restore audit entry.
30. [ ] Follow the README manual launch instructions using two terminals. Stop only the API, refresh the UI and check the offline notice. Restart FastAPI and click Retry. Verify the original records return.
31. [ ] Stop both instances. Run `.\.venv\Scripts\python.exe -m unittest -v`. Expect 45 passes, including migrations, transactional rollback, validation and SQL restrictions. Confirm Git status excludes databases and the virtual environment.

## Known limitations

Viewer mode protects the interface only. Keep the API local. Demo dates age after initialization. Stored issue fields can differ from computed overdue status. Filters are session-only, reminders require manual sending and replacement costs are estimates. See the [complete limitations](README.md#known-limitations) before demonstrating the project.
