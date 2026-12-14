export type Point = { x: number; y: number };
export type View = Point & { zoom: number };

export const finitePoint = (point: unknown): point is Point => {
  if (!point || typeof point !== 'object') return false;
  const p = point as Point;
  return Number.isFinite(p.x) && Number.isFinite(p.y);
};

/**  After converting diagram coordinates to screen coordinates, constrain title bar positioning to prevent dragging entire module outside operable area .  */
export function keepHeaderVisible(
  point: Point,
  view: View,
  pane: { width: number; height: number },
  nodeWidth: number,
): Point {
  if (
    !finitePoint(point) ||
    !finitePoint(view) ||
    !Number.isFinite(view.zoom) ||
    view.zoom <= 0 ||
    pane.width < 40 ||
    pane.height < 100
  )
    return point;
  const width = Math.max(1, nodeWidth) * view.zoom;
  const grip = Math.min(width, 140, pane.width - 24);
  const screenX = Math.min(
    pane.width - grip - 8,
    Math.max(8 - width + grip, view.x + point.x * view.zoom),
  );
  const screenY = Math.min(pane.height - 44, Math.max(64, view.y + point.y * view.zoom));
  return { x: (screenX - view.x) / view.zoom, y: (screenY - view.y) / view.zoom };
}

/**  Drag-end notification may contain only dragging State: empty coordinates must not overwrite the last valid position .  */
export function positionChanges(
  previous: Record<string, Point>,
  changes: Iterable<{ id: string; type: string; position?: Point }>,
  adjust: (point: Point, id: string) => Point = (point) => point,
) {
  let next = previous;
  for (const change of changes) {
    if (change.type !== 'position' || !finitePoint(change.position)) continue;
    const point = adjust(change.position, change.id);
    if (!finitePoint(point)) continue;
    if (next === previous) next = { ...previous };
    next[change.id] = { x: point.x, y: point.y };
  }
  return next;
}
