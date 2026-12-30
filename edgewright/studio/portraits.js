// Self-contained AI badges. Only the local drawings below enter the generated markup.
(() => {
  'use strict';

  // Background, rim shadow, enamel, edge highlight, LED phosphor.
  const colors = {
    aqua: ['#BBF4F2', '#116184', '#09ACBF', '#5CF8E3', '#4CFFEA'],
    blue: ['#CEE6FF', '#29499F', '#4684FA', '#91CEFF', '#55F1FF'],
    violet: ['#E4DCFF', '#4C39A0', '#8861F6', '#C8A5FF', '#D2AEFF'],
    rose: ['#FFE0EF', '#98316E', '#EF5297', '#FFAFD7', '#FF98D8'],
    green: ['#C8F7DA', '#12615F', '#0EBA86', '#87FFBD', '#71FFC3'],
    amber: ['#FFEBB1', '#AC551B', '#FFA618', '#FFE969', '#FFDF58'],
    coral: ['#FFDED1', '#AF3946', '#FB6454', '#FFAC79', '#FFAA66'],
    lime: ['#E0F8B6', '#367344', '#80BE24', '#D7FF60', '#CBFF69'],
  };

  // Tool, enamel, chassis, screen, side module, tilt in degrees.
  const fleet = new Map([
    ['owner', ['crown', 'amber', 'bubble', 'happy', 'pods', -5]],
    ['architect', ['prism', 'aqua', 'shield', 'beam', 'fins', 0]],
    ['product', ['idea', 'coral', 'bubble', 'wink', 'pods', 7]],
    ['components', ['chip', 'lime', 'square', 'beam', 'pins', -3]],
    ['library', ['grid', 'violet', 'square', 'pixel', 'pods', 3]],
    ['schematic', ['nodes', 'blue', 'shield', 'happy', 'tabs', -5]],
    ['power', ['bolt', 'amber', 'square', 'beam', 'fins', 5]],
    ['analog', ['wave', 'rose', 'wide', 'beam', 'tabs', 0]],
    ['rf', ['radio', 'aqua', 'bubble', 'happy', 'discs', -6]],
    ['mechanical', ['gear', 'amber', 'shield', 'pixel', 'discs', -4]],
    ['assembly', ['wrench', 'blue', 'square', 'happy', 'tabs', 4]],
    ['layout', ['target', 'green', 'square', 'beam', 'tabs', -4]],
    ['routing', ['tracks', 'blue', 'wide', 'wink', 'fins', 5]],
    ['pcb-design', ['board', 'green', 'shield', 'happy', 'pins', 0]],
    ['flex', ['ribbon', 'violet', 'wide', 'happy', 'fins', -7]],
    ['simulation', ['orbit', 'violet', 'bubble', 'beam', 'pods', 4]],
    ['embedded', ['socket', 'coral', 'square', 'pixel', 'pins', 0]],
    ['firmware', ['code', 'violet', 'shield', 'pixel', 'discs', -5]],
    ['sourcing', ['parcel', 'rose', 'shield', 'happy', 'tabs', 6]],
    ['manufacturing', ['roller', 'green', 'wide', 'pixel', 'discs', 2]],
    ['test', ['probe', 'coral', 'bubble', 'beam', 'fins', -6]],
    ['review', ['check', 'blue', 'shield', 'beam', 'pods', 0]],
    ['record', ['camera', 'rose', 'square', 'beam', 'discs', 5]],
    ['cut', ['slate', 'amber', 'wide', 'wink', 'discs', -6]],
    ['default', ['radioPin', 'aqua', 'bubble', 'beam', 'pods', 3]],
  ]);

  const white = '#FFFFFF';
  const navy = '#10213E';
  const rect = (x, y, w, h, r, color) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${color}"/>`;
  const dot = (x, y, r, color) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`;
  const paint = (d, fill) => `<path d="${d}" fill="${fill}"/>`;
  const line = (d, color, w) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${w}"/>`;
  const group = (t, body) => `<g transform="${t}">${body}</g>`;
  const mirror = (body) => group('translate(100 0) scale(-1 1)', body);
  const pair = (left) => left + mirror(left);

  // Each antenna is a single silhouette with a large cutout or a contrasting core.
  function antenna(tool, dark, main, light) {
    const ring = (x, y, r) => dot(x, y, r, dark) + dot(x, y, r - 2, main) + dot(x - 1, y - 1, 2, white);
    const base = rect(45, 17, 10, 15, 4, dark);
    switch (tool) {
      case 'crown':
        return (
          paint('M32 11L43 17L50 5L57 17L68 11L64 30H36Z', dark) +
          paint('M35 16L44 21L50 9L56 21L65 16L62 27H38Z', main) +
          pair(dot(33, 11, 3, main)) +
          dot(50, 20, 3.2, white)
        );
      case 'prism':
        return (
          base +
          paint('M50 3L65 11V23L50 31L35 23V11Z', dark) +
          paint('M50 6L61 12L50 18L39 12Z', light) +
          paint('M38 14L49 20V27L38 21Z', main) +
          paint('M62 14L52 20V27L62 21Z', white)
        );
      case 'idea':
        return (
          base +
          dot(50, 15, 10, dark) +
          dot(50, 15, 7.5, '#FFEA67') +
          line('M46 15L50 19L54 15M50 19V24', main, 2.5) +
          pair(line('M33 10L36 13', dark, 3))
        );
      case 'chip':
        return (
          pair(line('M35 10H42M35 17H42M35 24H42M45 5V12', dark, 3)) +
          rect(39, 7, 22, 21, 4, dark) +
          rect(43, 11, 14, 13, 2, light) +
          dot(47, 15, 2, dark)
        );
      case 'grid':
        return (
          rect(36, 5, 28, 25, 6, dark) + pair(rect(40, 9, 8, 7, 2, white) + rect(40, 19, 8, 7, 2, light))
        );
      case 'nodes':
        return line('M34 12H43L50 19V29M50 19L57 12H66', dark, 4) + pair(ring(34, 12, 6)) + ring(50, 19, 6);
      case 'bolt':
        return (
          paint('M48 4H63L54 13H64L41 32L45 20H36Z', dark) + paint('M49 7H56L48 16H56L46 24L49 17H42Z', light)
        );
      case 'wave':
        return base + line('M27 16H34L40 7L48 24L56 8L63 17H72', dark, 5) + dot(72, 17, 4, main);
      case 'radio':
        return line('M50 19V31M34 12Q50 -1 66 12M40 17Q50 9 60 17', dark, 4) + dot(50, 22, 4.5, main);
      case 'gear':
        return (
          [0, 45, 90, 135].map((a) => group(`rotate(${a} 50 18)`, rect(47, 4, 6, 28, 1, dark))).join('') +
          dot(50, 18, 11, dark) +
          dot(50, 18, 8, main) +
          dot(50, 18, 4, white)
        );
      case 'wrench':
        return (
          line('M42 30L56 16', dark, 8) +
          paint('M56 4Q44 6 49 19Q61 28 66 13L59 15L54 10Z', dark) +
          line('M44 28L53 19', light, 3)
        );
      case 'target':
        return (
          dot(50, 17, 11, dark) +
          dot(50, 17, 8, white) +
          line('M35 17H44M56 17H65M50 4V10M50 22V30', dark, 3) +
          dot(50, 17, 4, main)
        );
      case 'tracks':
        return line('M43 29V19L33 9M54 29V22L65 11', dark, 4) + ring(33, 10, 6) + ring(65, 11, 6);
      case 'board':
        return (
          rect(31, 7, 38, 25, 5, dark) +
          rect(34, 10, 32, 19, 3, main) +
          line('M40 25V15H50V22H60V15', white, 3) +
          dot(60, 15, 3, light)
        );
      case 'ribbon':
        return (
          line('M39 29C20 7 53 12 45 21C32 36 66 19 65 7', dark, 8) +
          line('M39 29C20 7 53 12 45 21C32 36 66 19 65 7', main, 4)
        );
      case 'orbit':
        return base + pair(line('M50 24C21 11 42 -5 61 19Q69 30 50 24', dark, 3)) + dot(50, 17, 5, main);
      case 'socket':
        return pair(line('M43 6V18', dark, 5)) + rect(36, 13, 28, 15, 4, dark) + rect(40, 16, 20, 5, 2, main);
      case 'code':
        return pair(line('M40 9L31 16L40 23', dark, 4)) + line('M53 7L47 25', main, 4);
      case 'parcel':
        return (
          paint('M36 8H64V29H36Z', dark) +
          rect(39, 11, 22, 16, 1, main) +
          rect(46, 9, 8, 9, 1, white) +
          line('M42 22H48', light, 2)
        );
      case 'roller':
        return rect(30, 8, 40, 18, 9, dark) + [39, 50, 61].map((x) => dot(x, 17, 4, light)).join('');
      case 'probe':
        return pair(
          line('M46 27L37 13M37 13L34 6', dark, 3) +
            line('M46 27L38 15', main, 7) +
            line('M34 17L41 13', dark, 3),
        );
      case 'check':
        return paint('M50 4L64 9L63 20L50 31L37 20L36 9Z', dark) + line('M43 16L48 21L57 12', '#6FFFE5', 4);
      case 'camera':
        return (
          rect(31, 8, 28, 21, 5, dark) +
          paint('M58 15L69 9V26L58 21Z', dark) +
          dot(45, 18, 7, white) +
          dot(45, 18, 5, '#FF355B')
        );
      case 'slate':
        return (
          rect(34, 17, 32, 12, 2, dark) +
          group(
            'rotate(-14 34 17)',
            rect(34, 10, 32, 7, 1, dark) + line('M40 11L44 16M51 11L55 16', white, 3),
          ) +
          line('M40 18L44 23M51 18L55 23', light, 3)
        );
      default:
        return base + ring(50, 13, 8);
    }
  }

  function sideModule(side, dark, main, light) {
    switch (side) {
      case 'fins':
        return (
          paint('M3 37L22 47L17 67L8 61Z', dark) +
          paint('M6 42L20 50L17 62L10 59Z', main) +
          line('M9 48L14 51', light, 3)
        );
      case 'pins':
        return [41, 51, 61].map((y) => rect(4, y, 14, 7, 3, dark) + rect(6, y + 1, 10, 3, 1, light)).join('');
      case 'discs':
        return dot(16, 54, 14, dark) + dot(16, 54, 11, main) + dot(16, 54, 7, light);
      case 'tabs':
        return rect(5, 40, 13, 29, 4, dark) + rect(7, 43, 10, 12, 2, main) + rect(7, 58, 10, 7, 2, light);
      default:
        return rect(4, 41, 20, 27, 10, dark) + rect(6, 43, 15, 21, 8, main) + rect(8, 47, 4, 9, 2, light);
    }
  }

  function display(mode, glow) {
    const emit = (open) => {
      const lamp = (c, w) => {
        if (open) return line('M30 57Q36 44 42 57', c, w);
        if (mode === 'pixel') return rect(30, 48, 12, 13, 3, c);
        return rect(31, 46, 10, 17, 5, c);
      };
      return (
        `<g opacity=".13" transform="translate(-14.4 -21.6) scale(1.4)">${lamp(glow, 9)}</g>` +
        lamp(glow, 6) +
        (open ? '' : line('M35 50L37 50', white, 2.5))
      );
    };
    return emit(mode === 'happy') + mirror(emit(mode === 'happy' || mode === 'wink'));
  }

  const shapes = {
    bubble: 'M50 25C76 25 87 36 87 56Q87 83 50 83Q13 83 13 56C13 36 24 25 50 25Z',
    square: 'M29 26H71Q86 26 86 41V67Q86 82 71 82H29Q14 82 14 67V41Q14 26 29 26Z',
    shield: 'M32 25H68Q75 25 81 33L87 44V63Q87 72 77 77L63 83H37L23 77Q13 72 13 63V44L19 33Q25 25 32 25Z',
    wide: 'M30 28H70Q83 28 87 43L89 59Q89 80 69 80H31Q11 80 11 59L13 43Q17 28 30 28Z',
  };

  function badge([tool, enamel, shape, mode, side, tilt]) {
    const [bg, dark, main, light, glow] = colors[enamel];
    const radius = { bubble: 20, wide: 15, shield: 13, square: 10 }[shape];
    const shell = shapes[shape];
    const layer = (factor, y, color) =>
      group(`translate(50 ${54 + y}) scale(${factor}) translate(-50 -54)`, paint(shell, color));
    const body =
      layer(1.04, 1, dark) +
      layer(1, 0, main) +
      layer(0.95, -1, '#B8D2EE') +
      layer(0.94, -3, white) +
      rect(18, 33, 64, 41, radius + 1, dark) +
      rect(20, 35, 60, 37, radius, navy) +
      paint('M25 51Q25 38 40 38H65Q72 38 75 45Q53 39 25 51Z', '#283D63') +
      line('M30 42L37 40', '#506589', 2.8) +
      display(mode, glow) +
      rect(43, 76, 14, 3, 1.5, main);
    const robot = antenna(tool, dark, main, light) + pair(sideModule(side, dark, main, light)) + body;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100" aria-hidden="true" stroke="none" stroke-linecap="round" stroke-linejoin="round">
      ${rect(0, 0, 100, 100, 0, bg)}
      <g opacity=".32">${dot(27, 12, 47, white)}</g>
      <ellipse cx="50" cy="90" rx="25" ry="4" fill="${dark}" opacity=".15"/>
      ${group(`rotate(${tilt} 50 54)`, robot)}
    </svg>`;
  }

  const badges = new Map([...fleet].map(([id, spec]) => [id, badge(spec)]));
  window.ewPortrait = (role, duties) => {
    const group = Array.isArray(role) ? role : duties || role?.duties || role?.roles;
    const key = typeof role === 'string' ? role : role?.role || role?.code;
    return badges.get(key) || badges.get(group?.[0]) || badges.get('default');
  };
})();
