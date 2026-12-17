-- Conservative visibility for the authored, static boulevard. Changing a
-- drawable's view mask leaves its rigid body, collision shape and node intact.
local V={}
V.__index=V
local cells=require("LuaScripts.StreetCells")
local indices={}
local alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
for i=1,64 do indices[alphabet:byte(i)]=i-1 end

local function sceneChecksum()
    local f=cache:GetFile("Scenes/Sunward.xml")
    if not f then return end
    local hash=f:GetChecksum()
    f:Close()
    return hash
end

function V.new(stage,nodes)
    local ok,hash=pcall(sceneChecksum)
    if not ok or hash~=cells.checksum then
        print("SUNWARD visibility disabled: scene checksum "..tostring(hash))
        return
    end
    local lookup={}
    for _,node in ipairs(nodes) do
        local id=tonumber(node.name:match("  (%d+)$"))
        if id then lookup[id]=node end
    end
    local items,original={},{}
    for i,id in ipairs(cells.ids) do
        local node=lookup[id]
        if not node then return end
        local model=node:GetComponent("StaticModel")
        items[i],original[i]=model,model.viewMask
    end
    print("SUNWARD visibility ready: "..#items.." static drawables")
    return setmetatable({stage=stage,items=items,original=original,enabled=true},V)
end

local function selection(s)
    local p=s.node.worldPosition
    if p.y<cells.low or p.y>cells.high then return end
    local x,z=math.floor(p.x/cells.step),math.floor(p.z/cells.step)
    if x < -128 or x >= 128 or z < -6 or z >= 63 then return end -- keep both key ranges disjoint
    local row=cells.masks[z*256+x]
    if not row then return end

    -- Keep the conservative fallback for untested sun and lens settings.
    local sun=s.sun.node.direction
    if sun.y>=-.58 or sun.x<0 or sun.z>0 or sun.x> -1.27*sun.y or sun.z<.66*sun.y then return end
    local cam=s.camera
    local shift=cam.projectionOffset
    if cam.fov>64 or cam.aspectRatio>2 or cam.zoom<1
        or math.abs(shift.x)>.01 or math.abs(shift.y)>.01 then return end
    -- A narrow eye-height interval is only safe for ordinary street walking.
    -- Crouching, jumps and higher shots retain the wider, 2 m fallback.
    if p.y>=cells.standingLow and p.y<=cells.standingHigh then
        local fx,fz=math.floor(p.x),math.floor(p.z)
        if fx>=-88 and fx<88 and fz>=-12 and fz<126 then
            return cells.masks[cells.fine+fz*256+fx] or row
        end
    end
    return row
end

local function expand(tag,count)
    return string.rep(tag=="-" and "A" or "/",indices[count:byte()]+1)
end

function V:update()
    local encoded=self.enabled and selection(self.stage) or nil
    if encoded==self.encoded then return end
    self.encoded=encoded
    local row=encoded and encoded:gsub("([_%-])(.)",expand) or nil
    local old=self.row
    if row==old then return end
    -- Each Base64 character covers six drawables. Touch only changed bits on
    -- a cell boundary. The tail of the final character is padded with zeros.
    local items,original=self.items,self.original
    for i=1,#(row or old) do
        local a=old and indices[old:byte(i)] or 0
        local b=row and indices[row:byte(i)] or 0
        if a~=b then
            local slot=i*6
            repeat
                if a%2~=b%2 then
                    items[slot].viewMask=b%2==1 and 0 or original[slot]
                end
                a,b=math.floor(a/2),math.floor(b/2)
                slot=slot-1
            until a==b
        end
    end
    self.row=row
end
return V
