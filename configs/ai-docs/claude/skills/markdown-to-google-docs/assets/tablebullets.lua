-- Turns every table into bullets, since the Google Docs built
-- from this docx must hold no tables.
--
-- Each body row becomes a bullet holding its first cell, with
-- one sub-bullet "<header>: <cell>" per other non-empty cell.
--
-- A headerless table's sub-bullet holds the cell alone, and a
-- caption becomes a paragraph before the list.

local function header_labels(t)
  local rows = t.head.rows
  local labels = {}
  if #rows == 0 then return labels end
  for i, cell in ipairs(rows[#rows].cells) do
    labels[i] = pandoc.utils.stringify(cell.contents)
  end
  return labels
end

-- Merges the label into the cell's first line when that line
-- is text, so the sub-bullet reads "ERP: SAS", not two lines.
local function labelled(blocks, label)
  if label == nil or label == '' then return blocks end
  local prefix = pandoc.Inlines(label .. ':')
  prefix:insert(pandoc.Space())
  local first = blocks[1]
  if first.t == 'Plain' or first.t == 'Para' then
    first.content = prefix .. first.content
  else
    blocks:insert(1, pandoc.Plain(prefix))
  end
  return blocks
end

local function row_item(row, labels)
  local cells = row.cells
  local item = pandoc.Blocks(cells[1] and cells[1].contents or {})
  local sub_items = {}
  for i = 2, #cells do
    if #cells[i].contents > 0 then
      table.insert(sub_items, labelled(cells[i].contents, labels[i]))
    end
  end

  -- An empty list would leave listend.lua no item to tag.
  if #sub_items > 0 then item:insert(pandoc.BulletList(sub_items)) end
  return item
end

-- Cells pair with header labels by position, so a merged cell
-- would shift every later cell under the wrong header.
local function refuse_merged_cells(rows)
  for _, row in ipairs(rows) do
    for _, cell in ipairs(row.cells) do
      if cell.row_span > 1 or cell.col_span > 1 then
        error('tablebullets.lua: a table has merged cells; '
          .. 'split them, since each cell becomes one labelled '
          .. 'bullet')
      end
    end
  end
end

function Table(t)
  refuse_merged_cells(t.head.rows)
  for _, body in ipairs(t.bodies) do refuse_merged_cells(body.body) end
  local labels = header_labels(t)
  local items = {}
  for _, body in ipairs(t.bodies) do
    for _, row in ipairs(body.body) do
      table.insert(items, row_item(row, labels))
    end
  end
  local blocks = {}
  for _, caption_block in ipairs(t.caption.long) do
    if caption_block.t == 'Plain' then
      caption_block = pandoc.Para(caption_block.content)
    end
    table.insert(blocks, caption_block)
  end
  if #items > 0 then table.insert(blocks, pandoc.BulletList(items)) end
  return blocks
end
