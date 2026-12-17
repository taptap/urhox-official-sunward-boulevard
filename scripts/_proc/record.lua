-- This is the same editable scene as Play. Each sample is a new 3D render.
local world, rtt, path, solarCentre
local job={}
local index, hold, sample=0,0,0
local width, height
local disk={}
local exposurePath
local function pattern(n)
    if disk[n] then return disk[n] end
    local p={}
    local m=n/2
    assert(n%2==0)
    -- Opposite pairs keep the centroid on the optical axis. Equal-area annuli
    -- with a golden-angle increment spread the lens samples across the pupil.
    local sum=0
    for i=0,m-1 do
        local radius=math.sqrt((i+0.5)/m)
        local a=math.pi*(math.sqrt(5)-1)*0.5*i+0.6
        local x,y=radius*math.cos(a),radius*math.sin(a)
        p[2*i+1]={x,y}
        p[2*i+2]={-x,-y}
    end
    -- Stratify shutter phase independently of the side of the entrance pupil.
    local function gcd(a,b) while b>0 do a,b=b,a%b end return a end
    local stride=math.floor(n*.381966)
    while gcd(n,stride)~=1 do stride=stride+1 end
    for i,v in ipairs(p) do
        local s=((i-1)*stride+math.floor(n/3))%n
        v[3]=(s+.5)/n-.5
        v[4]=((i-1)*(n-1)%n+.5)/n-.5
        v[5]=(((i-1)*(n-stride)+1)%n+.5)/n-.5
        sum=sum+v[3]
    end
    assert(math.abs(sum)<.00001)
    disk[n]=p
    return p
end

local function expose(task)
    local rate=task.track=="walk" and world.timeline.walkRate or world.timeline.fps
    if task.samples==1 then
        world.clock(task.frame/rate)
        world.seek(task.track,task.frame)
        return
    end
    local s=pattern(task.samples)[sample]
    local phase=s[3]*(task.track=="film" and .406 or .26)
    local row=world.key(task.track,task.frame,phase)
    world.clock(math.max(0,task.frame+phase)/rate)
    -- Multi-sample photography replaces the live viewport's screen-space DOF.
    world.pose(row,false)
    local shiftX,shiftY=0,0
    if task.track=="film" then
        -- Integrate the angular extent of the sun, independently rotated
        -- from the aperture samples. Near contact stays crisp while leaf
        -- shadows broaden with the distance from branch to pavement.
        local solar=pattern(task.samples)[(sample+task.samples/2-1)%task.samples+1]
        -- PCF has already softened the solar edge. Sample just its remaining angular spread.
        local halfAngle=world.sun.sourceAngle*.067
        world.sun.node.rotation=solarCentre*Quaternion(halfAngle*solar[2],-halfAngle*solar[1],0)
        local cut=world.timeline.cuts[row[8]]
        local radius=.0005*cut.lens/cut.fstop
        local dx,dy=radius*s[1],radius*s[2]
        world.node.position=world.node.position+world.node.rotation*Vector3(dx,dy,0)
        -- An asymmetric frustum keeps the focus plane stationary, while the
        -- rest of the scene has true parallax, including glass and occlusions.
        shiftX=dx*cut.lens/(36.0*row[7])
        shiftY=dy*cut.lens/(20.25*row[7])
    end
    world.camera:SetProjectionOffset(Vector2(shiftX+s[4]/width,shiftY+s[5]/height))
end

local function advance()
    index=index+1
    local task=job[index]
    if not task then
        print("SUNWARD RECORDED "..tostring(index-1))
        engine:Exit()
        return
    end
    hold=task.pause
    sample=1
    expose(task)
end
local function setup()
    local cwd=fileSystem:GetCurrentDir():gsub("\\","/")
    local file=File(cwd..".cache/camera.job",FILE_READ)
    assert(file:IsOpen(),"camera.job missing")
    local batch=file:ReadLine()
    assert(batch:match("^[%a%d_%-]+$"))
    local w,h,subfolder=file:ReadLine():match("^(%d+) (%d+) ?([%w_%-]*)$")
    width,height=tonumber(w),tonumber(h)
    assert(width and height)
    print("SUNWARD target "..width.."x"..height.." actual "..graphics.width.."x"..graphics.height)
    path=cwd..".cache/"..batch.."/"
    exposurePath=path..subfolder.."/"
    while not file.eof do
        local track,frame,pause,ext,n=file:ReadLine():match("^(%a+) (%d+) (%d+) (%a+) (%d+)$")
        if track then
            job[#job+1]={track=track,frame=tonumber(frame),pause=tonumber(pause),ext=ext,samples=tonumber(n)}
        end
    end
    file:Close()
    assert(#job>0)
    world=require("LuaScripts.Stage").open()
    -- Optional local vehicle reel. Its keys are isolated to this recording
    -- process. Play, F7, the main movie and the walking camera stay untouched.
    if batch:match("^coachwork%-") then
        local keyfile=File(path.."camera.keys",FILE_READ)
        assert(keyfile:IsOpen(),"missing vehicle camera keys")
        local take=world.timeline
        take.film={}
        take.cuts={}
        while not keyfile.eof do
            local row={}
            for key in keyfile:ReadLine():gmatch("%S+") do
                row[#row+1]=assert(tonumber(key))
            end
            if #row>0 then
                assert(#row==10 and row[7]>0 and row[9]>0 and row[10]>0)
                take.cuts[row[8]]={lens=row[9],fstop=row[10]}
                take.film[#take.film+1]=row
            end
        end
        keyfile:Close()
        assert(#take.film>0)
    end
    solarCentre=world.sun.node.rotation
    renderer:SetNumViewports(0)
    rtt=Texture2D()
    rtt:SetNumLevels(1)
    rtt:SetSRGB(true)
    assert(rtt:SetSize(width,height,Graphics:GetRGBAFormat(),TEXTURE_RENDERTARGET),"native target size")
    local surface=rtt:GetRenderSurface()
    surface:SetViewport(0,world.viewport)
    surface:SetUpdateMode(SURFACE_UPDATEALWAYS)
    world.camera.autoAspectRatio=false
    world.camera.aspectRatio=width/height
    print("SUNWARD offscreen "..surface.width.."x"..surface.height)
    world.scene:SetTimeScale(0)
    advance()
    SubscribeToEvent("EndRendering","SunwardRendered")
end
local function record()
    if hold>0 then hold=hold-1 return end
    local t=job[index]
    if not t then return end
    local stem=string.format("%s%s_%05d",t.samples>1 and exposurePath or path,t.track,t.frame)
    if t.samples>1 then stem=stem..string.format("_s%03d",sample) end
    local fn=stem.."."..t.ext
    local image=assert(rtt:GetImage(),"render target readback")
    assert(image.width==width and image.height==height,"readback size")
    if t.ext=="bmp" then assert(image:SaveBMP(fn),fn)
    else assert(image:SavePNG(fn),fn) end
    -- GetImage hands ownership of the readback to the script.
    image:Dispose()
    image=nil
    if sample%8==0 or sample==t.samples then collectgarbage("step",192) end
    if sample<t.samples then
        sample=sample+1
        expose(t)
        return
    end
    if index<=4 or index%12==0 or index==#job then
        print(string.format("SUNWARD frame %d/%d, %s %d x%d, %dx%d, draws %d, tris %d, sky %s",index,#job,t.track,t.frame,t.samples,width,height,renderer:GetNumBatches(),renderer:GetNumPrimitives(),tostring(world.capture.ready)))
    end
    advance()
end
function SunwardRendered()
    local ok,err=pcall(record)
    if not ok then print("SUNWARD ERROR "..tostring(err)) engine:Exit() end
end
function Start()
    local ok,err=pcall(setup)
    if not ok then print("SUNWARD ERROR "..tostring(err)) engine:Exit() end
end
