-- Offline acceptance test on the exact disk scene. No game input or desktop events are injected.
-- Exercise actual drawables synchronously. The offline audit exits before the
-- normal PostUpdate callback can run.
local function checkVisibility(stage)
    local vis=assert(stage.visibility,"street visibility not loaded")
    assert(vis.enabled and #vis.items>0,"street visibility disabled or empty")
    local position=stage.node.position
    local original={}
    for i,model in ipairs(vis.items) do original[i]=model.viewMask end

    local function sample(x,height)
        stage.node.position=Vector3(x,height,1.5)
        vis:update()
        local hidden={}
        for i,model in ipairs(vis.items) do
            if model.viewMask~=original[i] then
                assert(model.viewMask==0,"unexpected change to a drawable mask")
                hidden[#hidden+1]=i
            end
        end
        return table.concat(hidden,",")
    end

    -- Adjacent 1 m standing cells share a 2 m crouching cell.
    local left=sample(74.5,1.7)
    local right=sample(75.5,1.7)
    assert(left~="" and right~="" and left~=right,"standing cells did not change")
    local low=sample(75.5,1.01)
    assert(low~="" and low~=right and sample(74.5,1.01)==low,"crouching cell")
    assert(sample(74.5,1.7)==left,"standing masks not restored")
    vis.enabled=false
    assert(sample(74.5,1.7)=="","disabled visibility left hidden models")
    vis.enabled=true
    assert(sample(74.5,1.7)==left,"visibility did not resume")
    assert(sample(1000,1.7)=="","outside coverage left hidden models")
    stage.node.position=position
    print("SUNWARD checked visibility cells, eye height and mask restoration")
end

local function audit()
    local stage=require("LuaScripts.Stage").open()
    local world=stage.scene
    assert(stage.sun:GetTemporalShadows() and renderer:GetTemporalShadows(),"directional temporal shadows")
    assert(renderer:GetTemporalShadowStaticCache(),"static depth cache request")
    local periods=stage.sun:GetTemporalShadowIntervals()
    assert(periods.x==1 and periods.y==1 and periods.z==2 and periods.w==4,"sun update intervals")
    print("SUNWARD temporal sun 1/1/2/4, static depth requested, budget "..renderer:GetTemporalShadowMaxBytes())
    assert(stage.zone.tonemapMode==TONEMAP_MODE_LUT and stage.zone.tonemapLUT,"missing colour grade")
    assert(stage.zone.tonemapLUT.size==32,"colour grade")
    assert(#world:GetChildrenWithComponent("Camera",true)==1,"expected one scene camera")
    assert(cache:GetResource("Material","Materials/Sunward/plateGlass.xml"),"storefront glass")
    print("SUNWARD grade active, one scene camera, storefront glass loaded")
    assert(math.abs(stage.camera.fov-stage.timeline.walk[1][6])<.0001,"editor and player camera")
    print(string.format("SUNWARD matching editor and walking FOV %.6f",stage.camera.fov))
    checkVisibility(stage)
    local player=require("LuaScripts.Walk").new(stage)
    local physics=player.physics
    local nodes=world:GetChildrenWithComponent("StaticModel",true)
    local slots,solids=0,0
    for _,n in ipairs(nodes) do
        local m=n:GetComponent("StaticModel")
        assert(m.model,n.name)
        for j=0,m.numGeometries-1 do
            assert(m:GetMaterial(j),n.name.." slot "..j)
            slots=slots+1
        end
        if n:GetComponent("CollisionShape") then
            assert(n:GetComponent("RigidBody") and n:GetComponent("CollisionShape").model,n.name)
            solids=solids+1
        end
    end
    assert(#nodes==4204 and slots==18597 and solids==1081,"registry / placements")
    print("SUNWARD actual actors "..#nodes.." material slots "..slots.." solid meshes "..solids)
    for i=0,6 do
        stage.seek("views",i)
        local v=stage.timeline.views[i+1]
        assert((stage.node.position-Vector3(v[1],v[2],v[3])):Length()<.0001)
    end
    for label,n in pairs({film=1043,walk=1019}) do
        assert(#stage.timeline[label]==n)
        for i=0,n-1 do
            stage.seek(label,i)
            local v=stage.timeline[label][i+1]
            assert((stage.node.position-Vector3(v[1],v[2],v[3])):Length()<.0001)
            assert(math.abs(stage.camera.fov-v[6])<.0001)
        end
    end
    print("SUNWARD checked 7 views 1043 camera keys 1019 walk keys")
    local path=fileSystem:GetCurrentDir()
    local f=File(path.."production/contacts.txt",FILE_READ)
    assert(f:IsOpen(),"open contacts")
    local passed,total=0,0
    while not f.eof do
        local row={}
        for token in f:ReadLine():gmatch("%S+") do row[#row+1]=token end
        if #row>0 then
            assert(#row==8,"record "..#row)
            local a=Vector3(tonumber(row[2]),tonumber(row[3]),tonumber(row[4]))
            local b=Vector3(tonumber(row[5]),tonumber(row[6]),tonumber(row[7]))
            local hits=physics:Raycast(Ray(a,(b-a):Normalized()),(b-a):Length(),1)
            total=total+1
            local ok=false
            local found=""
            for _,hit in ipairs(hits) do
                local name=hit.body.node.name:match("^(.-)  %d+$")
                if name and (","..row[8]..","):find(","..name..",",1,true) then ok=true break end
                if name and #found<85 then found=found..name.." " end
            end
            if ok then passed=passed+1 else print("SUNWARD missing "..row[1].." "..total.." ["..found.."]") end
        end
    end
    f:Close()
    print("SUNWARD collisions "..passed.."/"..total)
    local function drive(t,fw,right,sprint,crouch,jump)
        for i=1,math.floor(t*60+0.51) do player:update(1/60,fw,right,sprint,crouch,i==1 and jump,0,0) end
    end
    player:reset()
    local start=player.pos
    drive(1,1,0,false,false,false)
    local ordinary=(player.pos-start):Length()
    local after=player.pos
    drive(1,1,0,true,false,false)
    local sprint=(player.pos-after):Length()
    drive(.55,0,0,false,true,false)
    local low=stage.node.position.y-player.pos.y
    drive(.6,0,0,false,false,false)
    local high=stage.node.position.y-player.pos.y
    local y0=player.pos.y
    drive(.36,0,0,false,false,true)
    local jump=player.pos.y-y0
    drive(.75,0,0,false,false,false)
    local landing=player.pos.y-y0
    print(string.format("SUNWARD motion walk=%.4f sprint=%.4f crouch=%.4f eye=%.4f jump=%.4f landing=%.4f",ordinary,sprint,low,high,jump,landing))
    player:update(1/60,0,0,false,false,false,112,-76)
    local look=math.abs(player.yaw-stage.timeline.walk[1][5])+math.abs(player.pitch-stage.timeline.walk[1][4])
    player:reset()
    player.pos=Vector3(48,0,3.2)
    player.yaw=0
    drive(1.21,1,0,true,false,false)
    local rise=player.pos.y
    print("SUNWARD sidewalk "..tostring(player.pos))
    player:reset()
    player.pos=Vector3(-30,0,109.5)
    player.yaw=180
    drive(1.45,1,0,true,false,false)
    local endZ=player.pos.z
    print("SUNWARD hero stop "..tostring(player.pos))
    assert(ordinary>2.5 and ordinary<3.12 and sprint>5.91 and sprint<6.83)
    assert(math.abs(low-1.01)<.01 and math.abs(high-1.70)<.01 and look>10)
    assert(jump>.5 and math.abs(landing)<.02 and math.abs(rise-.156)<.04 and endZ>106.5 and endZ<108.5)
    assert(total==75 and passed==total)
    local Playback=require("LuaScripts.Playback")
    for _,label in ipairs({"film","walk"}) do
        local t=Playback.new(stage,label)
        assert(t.frame==0 and not t.paused)
        local bookmarks=label=="film" and 13 or 3
        assert(#t.stops==bookmarks)
        for i,point in ipairs(t.stops) do
            t:bookmark(1)
            assert(t.frame==point and t.paused)
            local k=stage.timeline[label][point+1]
            assert((stage.node.position-Vector3(k[1],k[2],k[3])):Length()<.0001)
            if label=="film" then assert(k[8]==i) end
            t:update(.08)
            assert(t.frame==point)
            t:step(1)
            assert(t.frame==point+1)
            t:step(-1)
        end
        t:bookmark(1)
        assert(t.frame==t.stops[1])
        t:bookmark(-1)
        assert(t.frame==t.stops[bookmarks])
        t:toggle()
        assert(t:update(.1) and not t.paused)
        t:set(t.total-1)
        assert(t:update(.31/t.rate) and t:update(.51/t.rate) and not t:update(.24/t.rate))
    end
    stage.scene:SetTimeScale(1)
    print("SUNWARD verified review transport, 13 film and 3 street bookmarks")
    local display=require("LuaScripts.Display").new(stage)
    display:set(true)
    assert(display.quick and #display.items>1500)
    assert(renderer:GetShadowPCFSamples()==4,"lightweight shadow samples")
    for _,q in ipairs(display.items) do
        assert(q[1].drawDistance>0 and q[1].drawDistance<=q[4][1])
        assert(q[1].shadowDistance>0 and q[1].shadowDistance<=q[4][2])
    end
    display:set(false)
    assert(not display.quick and renderer:GetShadowPCFSamples()==16,"restore full shadows")
    for _,q in ipairs(display.items) do
        assert(q[1].drawDistance==q[2] and q[1].shadowDistance==q[3])
    end
    print("SUNWARD checked street detail and exact distance restoration")
    print("SUNWARD AUDIT PASS")
end
function Start()
    local ok,err=pcall(audit)
    if not ok then print("SUNWARD AUDIT ERROR "..tostring(err)) end
    engine:Exit()
end
