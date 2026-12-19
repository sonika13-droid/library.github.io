# Reading room · Visual QA

The browser run used the isolated, populated demo in Chrome. Each check below means the requested tab became active, the theme marker matched, no Streamlit exception appeared and the main pane had no horizontal overflow. The 360 px runs also emulated reduced motion. Wide tables and the tab strip intentionally scroll inside their own containers.

| View | Light 1440 | Dark 1440 | Light 768 | Dark 768 | Light 360 reduced | Dark 360 reduced |
|---|---|---|---|---|---|---|
| Dashboard | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Catalog | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Register | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Add Loan | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Students | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Database Explorer | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Insights | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Activity Log | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## Repeatable review

1. Run the demo with PowerShell 7 using `.\run.ps1 -Demo`. Check the sidebar health indicator and demo banner. Use Settings to switch themes, motion preferences and text sizes.
2. Resize to the three widths above. Check the headline, date, both hero buttons, KPI labels, weekly spotlight, rings and reminder text. Scroll the main pane and use Back to top.
3. Browse catalog, select a genre and inspect a cover. Open a book, download its QR label and check that Issue this book preselects an available title.
4. Open the Register. Check zebra rows, inline status text, Actions and the selected-row toolbar. Dismiss a deletion without confirming. Check the report dialog.
5. In Add Loan choose Student, Book and Dates, then review Confirm. Go back to correct the deadline. Check the out-of-stock warning. Use a disposable register for saving.
6. Search for a student and review their profile. Check readable IDs, due dates, history and totals. Inspect each group of global search results.
7. Scroll the Database Explorer grid horizontally. Review Insights chart labels and tooltips. Expand an Activity Log entry. Verify keyboard focus remains visible.
8. Open the showcase at all three widths. Navigate to the tour, cycle the four screenshots, expand the FAQ and follow the setup link.

## Scope and limitations

- Streamlit manages native controls and charts. Chart containers and render surfaces reveal on entry. Individual Vega marks do not have independent draw timelines. Native dataframes retain their internal rendering and scrolling.
- The four-stage form keeps previous widgets mounted so values survive navigation. The narrow layout uses stacked register rows and a horizontally scrollable tab strip.
- Auto follows Streamlit's active theme, including system preference when Streamlit is set to follow it. The app's own settings apply to the current session. Some browser-native controls and menus follow the host theme.
- The requested components.v1.html bridge works on the pinned Streamlit version but emits a deprecation notice. If the host prevents parent access, native actions still work and CSS handles supported entrance effects. Live search then commits on Enter or blur.
- Motion uses transforms and opacity for most effects, plus a short SVG stroke and a clipped headline. System reduced-motion takes precedence. The static landing page uses native links and details elements.
- Chrome viewport checks are not a formal WCAG audit, screen-reader test, cross-browser certification or Lighthouse score. The public page is a showcase, not a hosted SQLite application.
