-- Metres, Y up. Sweep the rounded player profile against the authored static bodies.
local W={}
W.__index=W
local function clamp(v,a,b) return math.min(math.max(v,a),b) end
local up=Vector3(0,1,0)
local down=Vector3(0,-1,0)
local radius,step=0.308,0.32
local function approach(a,b,d)
    if a<b then return math.min(a+d,b) end
    return math.max(a-d,b)
end
function W.new(stage)
    local self=setmetatable({stage=stage},W)
    self.physics=assert(stage.scene:GetComponent("PhysicsWorld"),"collision world")
    self.physics.updateEnabled=false
    self:reset()
    return self
end
function W:reset()
    local pt=self.stage.timeline.walk[1]
    self.pos=Vector3(pt[1],pt[2]-1.70,pt[3])
    self.yaw,self.pitch=pt[5],pt[4]
    self.vx,self.vz,self.vy=0,0,0
    self.eye=1.70
    self.grounded=true
    self.crouching=false
    self:show()
end
function W:show()
    self.stage.aerial(false)
    self.stage.node.position=self.pos+up*self.eye
    self.stage.node.rotation=Quaternion(self.pitch,self.yaw,0)
    self.stage.camera.fov=self.stage.timeline.walk[1][6]
    self.stage.dof.enabled=false
end
function W:ground(origin,distance)
    local hit=self.physics:RaycastSingle(Ray(origin,down),distance,1)
    if hit.body and hit.normal.y>0.49 then return hit.position.y,hit.body.node.name end
end
function W:resume(view)
    if view==0 then self:show() return end
    local node=self.stage.node
    local row=self.stage.timeline.views[1+view]
    local p=Vector3(row[1],row[2],row[3])
    local y=self:ground(p,5)
    if y and y<0.6 then self.pos=Vector3(p.x,y,p.z) end
    self.yaw,self.pitch=row[5],row[4]
    self.vx,self.vz,self.vy=0,0,0
    self:show()
end

function W:sweep(dir,amount)
    local closest=amount
    local normal=nil
    local height=self.crouching and 1.08 or 1.84
    local low=radius+(self.grounded and step or 0.045)
    local top=height-radius
    for i=0,2 do
        local center=self.pos+up*(low+(top-low)*0.5*i)
        local hit=self.physics:SphereCast(Ray(center,dir),radius,amount+0.005,1)
        if hit.body and hit.normal.y<0.63 and hit.normal:DotProduct(dir)<-0.001 then
            local dist=math.max(0,(amount+0.005)*hit.hitFraction-0.005)
            if dist<closest then closest,normal=dist,hit.normal end
        end
    end
    return closest,normal
end

function W:slide(delta)
    for attempt=1,3 do
        local amount=delta:Length()
        if amount<0.00001 then break end
        local dir=delta*(1/amount)
        local travel,n=self:sweep(dir,amount)
        self.pos=self.pos+dir*travel
        if not n then break end
        local horizontal=Vector3(n.x,0,n.z):Normalized()
        delta=(dir-horizontal*dir:DotProduct(horizontal))*(amount-travel)
    end
end

function W:tick(dt,forward,right,fast,crouch,jump)
    self.grounded=self.grounded or false
    if crouch and self.grounded then self.crouching=true
    elseif self.crouching then
        local ceiling=self.physics:SphereCast(Ray(self.pos+up*0.766,up),radius,0.768,1)
        self.crouching=ceiling.body~=nil
    end
    if jump and self.grounded and not self.crouching then self.vy=3.75 self.grounded=false end
    local speed=self.crouching and 1.55 or (fast and 6.75 or 3.05)
    local d=math.max(1,math.sqrt(forward*forward+right*right))
    local sn,cs=math.sin(math.rad(self.yaw)),math.cos(math.rad(self.yaw))
    local accel=dt*19.5*(self.grounded and 1 or .29)
    self.vx=approach(self.vx,(sn*forward+cs*right)*speed/d,accel)
    self.vz=approach(self.vz,(cs*forward-sn*right)*speed/d,accel)
    self:slide(Vector3(self.vx*dt,0,self.vz*dt))
    local y=self.pos.y
    if self.vy>0 then
        local hit=self.physics:SphereCast(Ray(self.pos+up*1.526,up),radius,self.vy*dt+0.006,1)
        if hit.body then self.vy=0 end
    end
    self.vy=math.max(-23,self.vy-dt*9.81)
    local nextY=y+self.vy*dt
    local rise=self.grounded and step or 0.027
    local floorY=self:ground(self.pos+up*(rise+0.005),rise+math.max(0.4,y-nextY+0.04))
    if floorY and self.vy<=0 and floorY>=nextY-(self.grounded and step or 0.003) then
        self.vy,nextY,self.grounded=0,floorY,true
    else
        self.grounded=false
    end
    self.pos=Vector3(self.pos.x,nextY,self.pos.z)
    if nextY < -4 then self:reset() return end
    local target=self.crouching and 1.01 or 1.70
    self.eye=self.eye+(target-self.eye)*math.min(1,dt*16)
end
function W:update(dt,forward,right,fast,crouch,jump,dx,dy)
    self.yaw=self.yaw+(dx or 0)*0.105
    self.pitch=clamp(self.pitch+(dy or 0)*0.105,-87,87)
    dt=clamp(dt,0,0.12)
    local count=math.max(1,math.ceil(dt*80))
    for i=1,count do self:tick(dt/count,forward,right,fast,crouch,jump and i==1) end
    self:show()
end
return W
