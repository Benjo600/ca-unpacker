import type { ReactNode } from "react";

export interface Column<T> {
  /** Stable identity for React keys and the colgroup. */
  key: string;
  header: string;
  align?: "left" | "right";
  /** Any CSS width. Very narrow widths are what makes headers clip — avoid. */
  width?: string;
  /** Renders the cell in the figure face with tabular numerals. */
  fig?: boolean;
  /** Renders the cell in the mono identifier face, secondary ink. */
  id?: boolean;
  /** Long header text: shown as a title on the header cell. */
  hint?: string;
  cell: (row: T) => ReactNode;
}

export interface DataTableProps<T> {
  columns: readonly Column<T>[];
  rows: readonly T[];
  rowKey: (row: T, index: number) => string;
  /** Required: a table without a caption is unreadable to a screen reader. */
  caption: string;
  /** Trailing action column. Never wraps, never clips, always last. */
  actions?: (row: T) => ReactNode;
  actionsHeader?: string;
  actionsWidth?: string;
  /** Layout floor. Below this the wrapper scrolls instead of clipping cells. */
  minWidth?: number;
  /** Scroll box height; the header stays stuck to its top. */
  maxHeight?: number;
  loading?: boolean;
  loadingRows?: number;
  /** Rendered instead of the table when there are no rows and not loading. */
  empty?: ReactNode;
  /** Rendered in the fixed footer strip. */
  footer?: ReactNode;
  selectedKey?: string | null;
}

/** One skeleton row: three bars of varying width, no layout shift. */
function SkeletonRow({ columns }: { columns: number }) {
  return (
    <tr aria-hidden="true">
      {Array.from({ length: columns }, (_, index) => (
        <td key={index}>
          <span
            className="cu-skeleton__bar cu-skeleton__bar--row"
            style={{ width: index === 0 ? "72%" : index === 1 ? "46%" : "58%" }}
          />
        </td>
      ))}
    </tr>
  );
}

/**
 * The data table.
 *
 * Three defects of the legacy reconciliation table are fixed here by
 * construction, not by a per-screen override:
 *
 * - **Headers never clip.** `table-layout: fixed` plus a `min-width` floor
 *   means a narrow pane scrolls horizontally; it does not squeeze a header
 *   into an ellipsis. Header cells wrap to a second line instead.
 * - **The header is sticky.** `border-collapse: separate` is required for
 *   `position: sticky` on a `<th>` in Chromium (the collapsed model drops it),
 *   and the header cell carries an opaque background so rows cannot show
 *   through as they pass under it.
 * - **The action column never wraps.** It is the last column, `nowrap`, with
 *   its own width, so "Review" and "Hold" stay on one line at every size.
 */
export function DataTable<T>({
  columns,
  rows,
  rowKey,
  caption,
  actions,
  actionsHeader = "Actions",
  actionsWidth = "136px",
  minWidth = 860,
  maxHeight = 320,
  loading = false,
  loadingRows = 6,
  empty,
  footer,
  selectedKey = null,
}: DataTableProps<T>) {
  if (!loading && rows.length === 0 && empty) {
    return <div className="cu-table">{empty}</div>;
  }

  const columnCount = columns.length + (actions ? 1 : 0);

  return (
    <div className="cu-table">
      <div
        className="cu-table__scroll"
        style={{ maxHeight }}
        // A scrollable region needs to be reachable by keyboard, otherwise a
        // keyboard-only user cannot scroll the rows the header stays pinned to.
        tabIndex={0}
        role="region"
        aria-label={caption}
      >
        <table className="cu-table__el" style={{ minWidth }}>
          <caption className="cu-visually-hidden">{caption}</caption>
          <colgroup>
            {columns.map((column) => (
              <col key={column.key} style={column.width ? { width: column.width } : undefined} />
            ))}
            {actions && <col style={{ width: actionsWidth }} />}
          </colgroup>
          <thead>
            <tr>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  data-align={column.align ?? "left"}
                  title={column.hint}
                >
                  {column.header}
                </th>
              ))}
              {actions && (
                <th scope="col" data-col="actions">
                  {actionsHeader}
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {loading
              ? Array.from({ length: loadingRows }, (_, index) => (
                  <SkeletonRow key={`skeleton-${index}`} columns={columnCount} />
                ))
              : rows.map((row, index) => {
                  const key = rowKey(row, index);
                  return (
                    <tr
                      key={key}
                      data-selected={selectedKey !== null && selectedKey === key}
                      aria-current={selectedKey !== null && selectedKey === key ? true : undefined}
                    >
                      {columns.map((column) => (
                        <td
                          key={column.key}
                          data-align={column.align ?? "left"}
                          className={
                            column.fig ? "cu-num" : column.id ? "cu-id" : undefined
                          }
                        >
                          {column.cell(row)}
                        </td>
                      ))}
                      {actions && (
                        <td data-col="actions">
                          <div className="cu-table__actions">{actions(row)}</div>
                        </td>
                      )}
                    </tr>
                  );
                })}
          </tbody>
        </table>
      </div>
      {footer && <div className="cu-table__foot">{footer}</div>}
    </div>
  );
}
