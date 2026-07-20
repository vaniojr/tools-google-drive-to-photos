/**
 * Pure folder-selection rules (06-fluxos.md SS6: Click / CTRL·CMD Click /
 * SHIFT Select). Kept out of components so the behavior is unit-testable
 * without rendering a tree (CLAUDE.md Frontend Rules).
 *
 * Range selection (SHIFT) is scoped to the sibling list the clicked row
 * belongs to — the array of ids currently rendered at that level — rather
 * than a global flatten of the whole expanded tree. Cross-subtree ranges
 * are not defined by 06-fluxos.md and would require aggregating every
 * expanded node's loaded pages just to answer "what's between these two
 * rows"; sibling-scoped ranging covers the documented use case (selecting
 * several folders together) without that added state-tracking complexity.
 */

export type SelectionModifiers = {
  ctrlOrCmd: boolean
  shift: boolean
}

export type SelectionState = {
  selectedIds: ReadonlySet<string>
  anchorId: string | null
}

export const EMPTY_SELECTION: SelectionState = { selectedIds: new Set(), anchorId: null }

export function applyRowClick(
  state: SelectionState,
  clickedId: string,
  siblingOrder: readonly string[],
  modifiers: SelectionModifiers,
): SelectionState {
  if (modifiers.shift && state.anchorId !== null) {
    const range = rangeBetween(siblingOrder, state.anchorId, clickedId)
    const selectedIds = modifiers.ctrlOrCmd ? union(state.selectedIds, range) : new Set(range)
    return { selectedIds, anchorId: state.anchorId }
  }

  if (modifiers.ctrlOrCmd) {
    const selectedIds = new Set(state.selectedIds)
    if (selectedIds.has(clickedId)) {
      selectedIds.delete(clickedId)
    } else {
      selectedIds.add(clickedId)
    }
    return { selectedIds, anchorId: clickedId }
  }

  return { selectedIds: new Set([clickedId]), anchorId: clickedId }
}

/**
 * What a drag should carry: if the dragged row is already part of the
 * selection, the whole selection moves; otherwise the drag implicitly
 * (re)selects just that row first — the same convention as Finder/Explorer.
 */
export function selectionForDrag(state: SelectionState, draggedId: string): SelectionState {
  if (state.selectedIds.has(draggedId)) {
    return state
  }
  return { selectedIds: new Set([draggedId]), anchorId: draggedId }
}

function rangeBetween(order: readonly string[], fromId: string, toId: string): string[] {
  const fromIndex = order.indexOf(fromId)
  const toIndex = order.indexOf(toId)
  if (fromIndex === -1 || toIndex === -1) {
    return [toId]
  }
  const [start, end] = fromIndex <= toIndex ? [fromIndex, toIndex] : [toIndex, fromIndex]
  return order.slice(start, end + 1)
}

function union(a: ReadonlySet<string>, b: readonly string[]): Set<string> {
  const result = new Set(a)
  for (const id of b) {
    result.add(id)
  }
  return result
}
