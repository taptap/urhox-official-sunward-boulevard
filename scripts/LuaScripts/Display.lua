-- An opt-in roaming preset. The serialized scene, recording and initial view keep full detail.
local D={}
D.__index=D
local limits={
    GroveFig={223,81},PalmettoFar={241,88},YoungPalm={249,85},
    WallAir={83,46},Condenser={103,43},AccessCover={68,24},
    RoseBox={83,41},PeachBox={90,42},PeachBarrel={87,43},
    TableCoffee={59,27},TableFountain={60,27},BistroTable={98,50},
    Philodendron={85,40},Boxwood_0={125,61},Boxwood_1={125,61},Boxwood_2={125,61}
}
local function cap(prev,limit)
    if prev<=0 then return limit end
    return math.min(prev,limit)
end
function D.new(stage)
    return setmetatable({stage=stage,quick=false},D)
end
function D:prepare()
    self.items={}
    for _,node in ipairs(self.stage.scene:GetChildrenWithComponent("StaticModel",true)) do
        local id=node.name:match("^(.-)  %d+$")
        local range=limits[id]
        if range then
            local d=node:GetComponent("StaticModel")
            self.items[#self.items+1]={d,d.drawDistance,d.shadowDistance,range}
        end
    end
    self.originalSSR=self.stage.zone.ssrQuality or 3
    self.originalGI=self.stage.zone.ssgiQuality or 2
end
function D:set(quick)
    if self.quick==quick then return end
    if not self.items then self:prepare() end
    for _,item in ipairs(self.items) do
        local d,far,shadow,r=item[1],item[2],item[3],item[4]
        d.drawDistance=quick and cap(far,r[1]) or far
        d.shadowDistance=quick and cap(shadow,r[2]) or shadow
    end
    renderer:SetShadowMapSize(quick and 2048 or 4096)
    renderer:SetShadowPCFSamples(quick and 4 or 16)
    renderer:SetVolumetricFogQuality(quick and VOLUMETRIC_FOG_QUALITY_HIGH or VOLUMETRIC_FOG_QUALITY_ULTRA)
    self.stage.zone:SetSSRQuality(quick and 1 or self.originalSSR)
    self.stage.zone:SetSSGIQuality(quick and 1 or self.originalGI)
    self.stage.reflection.quick=quick
    self.quick=quick
    print("SUNWARD display "..(quick and "street" or "full").." adjusted "..#self.items)
end
return D
