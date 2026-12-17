-- One fresh Runtime per variant. This script is not loaded by Play.
-- Benchmarks do not log or read back images until the timed sequence has ended.
local stage, mode, folder, current, tick, previous, count
local plan, rows = {}, {}
local captures = {[87]=true,[177]=true,[316]=true,[392]=true,[416]=true,[625]=true,
                  [756]=true,[830]=true,[945]=true,[950]=true,[991]=true,[1018]=true}
for i=518,525 do captures[i]=true end
for i=985,989 do captures[i]=true end

-- Retain references during measurement. Hash only after the last frame, so a
-- camera crossing a cell boundary does not pay for hashing in its frame time.
local masks, poses = {}, {}
local function checksum(value, seed)
    local h=seed or 0
    for i=1,#value do h=(h*65599+value:byte(i))%2147483647 end
    return h
end

local function printRows()
    local cells=require("LuaScripts.StreetCells")
    -- The same bit string can address different objects if the ID order changes.
    local scene=checksum(table.concat(cells.ids,","),cells.checksum)
    local hashes={}
    for i,line in ipairs(rows) do
        local mask=masks[i]
        if not hashes[mask] then hashes[mask]=checksum(mask,scene) end
        local p=poses[i]
        local key=string.format("%.12g,%.12g,%.12g,%.12g,%.12g,%.12g",p[1],p[2],p[3],p[4],p[5],p[6])
        print(string.format("%s,%010d,%010d END",line,hashes[mask],checksum(key)))
    end
end

local function pose()
    local item=plan[current]
    if item.track=="walk" then
        stage.clock(tick/30)
        stage.seek("walk",tick)
    elseif tick==0 then
        stage.clock(item.track=="film" and item.index/24 or 0)
        stage.seek(item.track,item.index)
    end
end

local function advance()
    current=current+1
    tick=0
    if plan[current] then
        pose()
    else
        printRows()
        print("SUNCSM PASS "..mode.." frames="..#rows.." photos="..count)
        engine:Exit()
    end
end

local function capture(item)
    if item.track=="walk" and not captures[tick] then return end
    if item.track~="walk" and tick~=item.length-1 then return end
    local image=Image()
    local name=item.track..(item.track=="walk" and tick or item.index)
    assert(graphics:TakeScreenShot(image))
    assert(image:SavePNG(folder..mode.."-"..name..".png"))
    image:Dispose()
    count=count+1
end

local function frame()
    local now=Time:GetSystemTime()
    local item=plan[current]
    if not item then return end
    if item.photo then
        capture(item)
    elseif tick>=50 then
        local ts=renderer:GetTemporalShadowStatistics()
        local sc=renderer:GetTemporalShadowStaticCacheStatistics()
        local hr=renderer:GetTemporalShadowHardReasonStatistics()
        rows[#rows+1]=string.format(
            "SUNCSM DATA %s,%s,%d,%d,%d,%d,%.4f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d",
            mode,item.track,item.index,item.pass,tick,now-previous,graphics:GetMainThreadFrameTime(),
            renderer:GetNumBatches(),renderer:GetNumPrimitives(),renderer:GetTemporalShadowMemoryUse(),
            renderer:GetNumTemporalShadowAtlases(),ts.x,ts.y,ts.z,ts.w,sc.x,sc.y,sc.z,sc.w,
            hr.x,hr.y,hr.z,hr.w,stage.visibility.row and 1 or 0)
        masks[#rows]=stage.visibility.row or ""
        poses[#rows]=stage.key(item.track,item.track=="walk" and tick or item.index)
    end
    previous=now
    tick=tick+1
    if tick==item.length then advance() else pose() end
end

function SunShadowFrame()
    local ok,err=pcall(frame)
    if not ok then print("SUNCSM ERROR "..tostring(err));engine:Exit() end
end

local function start()
    mode="combo"
    for _,arg in ipairs(GetArguments()) do
        local key=arg:match("^%-sunmode=(%a+)$")
        if key then mode=key end
        local tag=arg:match("^%-sunstills=([%w_%-]+)$")
        if tag then
            local path=fileSystem:GetCurrentDir():gsub("\\","/")..".cache/sun-csm/"..tag
            assert(fileSystem:DirExists(path) or fileSystem:CreateDir(path,true),"cannot create "..path)
            assert(fileSystem:DirExists(path),"missing screenshot directory "..path)
            folder=path.."/"
        end
    end
    assert(mode=="plain" or mode=="temporal" or mode=="combo","unknown lighting variant")
    stage=require("LuaScripts.Stage").open()
    local sun=stage.sun
    assert(stage.visibility and #stage.scene:GetChildrenWithComponent("Camera",true)==1)
    assert(graphics.width==1920 and graphics.height==1080 and not graphics:GetVSync())
    assert(graphics:GetDeferredSupport() and renderer:GetShadowMapSize()==4096 and renderer:GetShadowPCFSamples()==16)
    assert(sun:GetTemporalShadows() and renderer:GetTemporalShadows() and renderer:GetTemporalShadowStaticCache(),
           "expected authored Temporal Shadows and static cache request")
    -- Keep the project defaults untouched for the combination. Disabling the
    -- light reproduces the old project with its global switches still true.
    if mode=="plain" then sun:SetTemporalShadows(false)
    elseif mode=="temporal" then renderer:SetTemporalShadowStaticCache(false) end
    local d=sun:GetTemporalShadowIntervals()
    print(string.format("SUNCSM config %s sun=%s global=%s cache=%s intervals=%g/%g/%g/%g map=%d pcf=%d budget=%d filter=%s far=%d",
        mode,tostring(sun:GetTemporalShadows()),tostring(renderer:GetTemporalShadows()),
        tostring(renderer:GetTemporalShadowStaticCache()),d.x,d.y,d.z,d.w,renderer:GetShadowMapSize(),
        renderer:GetShadowPCFSamples(),renderer:GetTemporalShadowMaxBytes(),tostring(renderer:GetTemporalShadowFilter()),
        renderer:GetTemporalShadowFarUpdates()))
    assert(d.x==1 and d.y==1 and d.z==2 and d.w==4)
    assert(sun:GetTemporalShadows()==(mode~="plain"))
    assert(renderer:GetTemporalShadowStaticCache()==(mode~="temporal"))
    stage.scene:SetTimeScale(0)
    for i=0,6 do plan[#plan+1]={track="views",index=i,pass=1,length=200} end
    for i=1,2 do plan[#plan+1]={track="walk",index=-1,pass=i,length=1019} end
    if folder then
        for i=0,6 do plan[#plan+1]={track="views",index=i,photo=true,length=64} end
        for _,i in ipairs({44,127,261,360,429,577,657,734,817,899,991}) do
            plan[#plan+1]={track="film",index=i,photo=true,length=64}
        end
        plan[#plan+1]={track="walk",index=-1,photo=true,length=1019}
    end
    current,count=0,0
    advance()
    SubscribeToEvent("EndRendering","SunShadowFrame")
end

function Start()
    local ok,err=pcall(start)
    if not ok then print("SUNCSM ERROR "..tostring(err));engine:Exit() end
end
