-- Tags the last paragraph of each top-level list item, its
-- sub-bullets included, as "List End", so a gap follows each
-- item and none falls inside it.
--
-- Plain is tagged too. Pandoc parses an item whose text runs
-- straight into its sub-bullets as tight, giving it a Plain,
-- even with blank lines between the items.
--
-- Untagged, that item runs into the next one; the handover
-- sources never write a truly tight top-level list.
--
-- The docx writer styles every Plain as Compact, ignoring the
-- Div's custom style, so a Plain becomes a Para first.
local function tag_last(blocks)
  local last = blocks[#blocks]
  if last == nil then return end
  if last.t == 'Plain' then last = pandoc.Para(last.content) end
  if last.t == 'Para' then
    blocks[#blocks] = pandoc.Div({ last }, { ['custom-style'] = 'List End' })
  elseif last.t == 'BulletList' or last.t == 'OrderedList' then
    tag_last(last.content[#last.content])
  end
end

local function tag_items(list)
  for _, item in ipairs(list.content) do tag_last(item) end
  return list
end

function Pandoc(doc)
  for _, block in ipairs(doc.blocks) do
    if block.t == 'BulletList' or block.t == 'OrderedList' then
      tag_items(block)
    end
  end
  return doc
end
