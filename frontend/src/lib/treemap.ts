export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** A squarified treemap: areas in proportion to `values` (positive, largest first). */
export function treemap(values: number[], width: number, height: number): Box[] {
  const sum = values.reduce((a, v) => a + v, 0);
  const areas = values.map((v) => (v / sum) * width * height);
  const boxes: Box[] = [];
  const left = { x: 0, y: 0, w: width, h: height };
  // how far from square the worst of a strip is, laid along `side`
  const worst = (strip: number[], side: number) => {
    const total = strip.reduce((a, v) => a + v, 0);
    return Math.max((side * side * Math.max(...strip)) / (total * total), (total * total) / (side * side * Math.min(...strip)));
  };
  for (let i = 0; i < areas.length;) {
    const tall = left.w >= left.h;
    const side = tall ? left.h : left.w;
    let end = i + 1;
    while (end < areas.length && worst(areas.slice(i, end + 1), side) <= worst(areas.slice(i, end), side)) end++;
    const strip = areas.slice(i, end);
    const thick = strip.reduce((a, v) => a + v, 0) / side;
    let at = 0;
    for (const area of strip) {
      const long = area / thick;
      boxes.push(tall ? { x: left.x, y: left.y + at, w: thick, h: long } : { x: left.x + at, y: left.y, w: long, h: thick });
      at += long;
    }
    if (tall) { left.x += thick; left.w -= thick; } else { left.y += thick; left.h -= thick; }
    i = end;
  }
  return boxes;
}
