-- In-world edit review. Marks match the full-size master stills in the offline viewer.
local P={}
P.__index=P
local marks={
    film={44,127,201,261,360,429,490,577,657,734,817,899,991},
    walk={177,521,991}
}
function P.new(stage,track)
    local self=setmetatable({stage=stage,track=track,frame=0,paused=false},P)
    self.rate=track=="film" and stage.timeline.fps or stage.timeline.walkRate
    self.total=#stage.timeline[track]
    self.stops=assert(marks[track])
    stage.scene:SetTimeScale(0)
    self:set(0)
    return self
end
function P:set(t)
    self.frame=math.max(0,math.min(self.total-1,t))
    local index=math.floor(self.frame)
    self.stage.clock(self.frame/self.rate)
    self.stage.seek(self.track,index,self.frame-index)
end
function P:toggle()
    self.paused=not self.paused
    if self.paused then self:set(math.floor(self.frame)) end
end
function P:step(direction)
    self.paused=true
    self:set(math.floor(self.frame)+direction)
end
function P:bookmark(direction)
    self.paused=true
    local t=math.floor(self.frame)
    local points=self.stops
    if direction>0 then
        for _,k in ipairs(points) do if k>t then self:set(k) return end end
        self:set(points[1])
    else
        for i=#points,1,-1 do if points[i]<t then self:set(points[i]) return end end
        self:set(points[#points])
    end
end
function P:update(dt)
    if self.paused then return true end
    local nextFrame=self.frame+dt*self.rate
    if nextFrame>=self.total then return false end
    -- Keep a fractional clock during the last frame without requesting an extra camera key.
    self:set(nextFrame)
    self.frame=nextFrame
    return true
end
return P
