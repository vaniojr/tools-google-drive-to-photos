import { describe, expect, it } from 'vitest'

import {
  EMPTY_SELECTION,
  applyRowClick,
  selectionForDrag,
} from '../../src/features/drive/driveSelection'

const SIBLINGS = ['a', 'b', 'c', 'd', 'e']

describe('applyRowClick', () => {
  it('selects only the clicked row on a plain click', () => {
    const result = applyRowClick(EMPTY_SELECTION, 'b', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    expect([...result.selectedIds]).toEqual(['b'])
    expect(result.anchorId).toBe('b')
  })

  it('replaces the selection on a plain click even if something was already selected', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'a', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    const result = applyRowClick(afterFirstClick, 'c', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    expect([...result.selectedIds]).toEqual(['c'])
  })

  it('toggles the clicked row into the selection on ctrl/cmd click', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'a', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    const result = applyRowClick(afterFirstClick, 'c', SIBLINGS, {
      ctrlOrCmd: true,
      shift: false,
    })

    expect(new Set(result.selectedIds)).toEqual(new Set(['a', 'c']))
    expect(result.anchorId).toBe('c')
  })

  it('toggles the clicked row out of the selection on a second ctrl/cmd click', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'a', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })
    const afterSecondClick = applyRowClick(afterFirstClick, 'c', SIBLINGS, {
      ctrlOrCmd: true,
      shift: false,
    })

    const result = applyRowClick(afterSecondClick, 'c', SIBLINGS, {
      ctrlOrCmd: true,
      shift: false,
    })

    expect([...result.selectedIds]).toEqual(['a'])
  })

  it('selects the inclusive range between the anchor and the shift-clicked row', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'b', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    const result = applyRowClick(afterFirstClick, 'd', SIBLINGS, {
      ctrlOrCmd: false,
      shift: true,
    })

    expect(new Set(result.selectedIds)).toEqual(new Set(['b', 'c', 'd']))
    expect(result.anchorId).toBe('b')
  })

  it('selects the same range regardless of click direction', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'd', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    const result = applyRowClick(afterFirstClick, 'b', SIBLINGS, {
      ctrlOrCmd: false,
      shift: true,
    })

    expect(new Set(result.selectedIds)).toEqual(new Set(['b', 'c', 'd']))
  })

  it('keeps the anchor fixed across repeated shift-clicks', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'b', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })
    const afterShiftClick = applyRowClick(afterFirstClick, 'd', SIBLINGS, {
      ctrlOrCmd: false,
      shift: true,
    })

    const result = applyRowClick(afterShiftClick, 'c', SIBLINGS, {
      ctrlOrCmd: false,
      shift: true,
    })

    expect(new Set(result.selectedIds)).toEqual(new Set(['b', 'c']))
    expect(result.anchorId).toBe('b')
  })

  it('adds the shift range to the existing selection when combined with ctrl/cmd', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'a', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })
    const afterCtrlClick = applyRowClick(afterFirstClick, 'e', SIBLINGS, {
      ctrlOrCmd: true,
      shift: false,
    })

    const result = applyRowClick(afterCtrlClick, 'd', SIBLINGS, {
      ctrlOrCmd: true,
      shift: true,
    })

    expect(new Set(result.selectedIds)).toEqual(new Set(['a', 'd', 'e']))
  })

  it('falls back to selecting just the clicked row when there is no anchor yet', () => {
    const result = applyRowClick(EMPTY_SELECTION, 'c', SIBLINGS, {
      ctrlOrCmd: false,
      shift: true,
    })

    expect([...result.selectedIds]).toEqual(['c'])
    expect(result.anchorId).toBe('c')
  })

  it('falls back to selecting just the clicked row when the anchor is outside the sibling list', () => {
    const foreignAnchorState = { selectedIds: new Set(['z']), anchorId: 'z' }

    const result = applyRowClick(foreignAnchorState, 'c', SIBLINGS, {
      ctrlOrCmd: false,
      shift: true,
    })

    expect([...result.selectedIds]).toEqual(['c'])
  })
})

describe('selectionForDrag', () => {
  it('keeps the current selection when dragging a row that is already selected', () => {
    const afterFirstClick = applyRowClick(EMPTY_SELECTION, 'a', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })
    const state = applyRowClick(afterFirstClick, 'b', SIBLINGS, { ctrlOrCmd: true, shift: false })

    const result = selectionForDrag(state, 'a')

    expect(new Set(result.selectedIds)).toEqual(new Set(['a', 'b']))
  })

  it('selects just the dragged row when it was not already part of the selection', () => {
    const state = applyRowClick(EMPTY_SELECTION, 'a', SIBLINGS, {
      ctrlOrCmd: false,
      shift: false,
    })

    const result = selectionForDrag(state, 'c')

    expect([...result.selectedIds]).toEqual(['c'])
    expect(result.anchorId).toBe('c')
  })
})
