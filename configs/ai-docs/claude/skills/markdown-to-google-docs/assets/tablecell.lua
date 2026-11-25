-- Wraps every table cell's blocks in a Div styled "Table Text",
-- so the docx carries a paragraph style Google Docs keeps.
-- Plain becomes Para, since the docx writer styles a Plain
-- block as Compact whatever Div holds it.
local function wrap(cell)
  local blocks = cell.contents:walk({ Plain = function(p) return pandoc.Para(p.content) end })
  cell.contents = { pandoc.Div(blocks, { ['custom-style'] = 'Table Text' }) }
  return cell
end
function Table(t)
  for _, row in ipairs(t.head.rows) do for i, c in ipairs(row.cells) do row.cells[i] = wrap(c) end end
  for _, body in ipairs(t.bodies) do
    for _, row in ipairs(body.body) do for i, c in ipairs(row.cells) do row.cells[i] = wrap(c) end end
  end
  return t
end
