// A 32-bit Direct3D 11 program: a window, buffers that change in every frame, and pixels that are read back and compared.
// i686-w64-mingw32-clang -O1 draw.c -o draw32.exe -ld3d11 -ld3dcompiler_47 -luser32 -luuid
#define COBJMACROS
#include <windows.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <stdio.h>

static void say(const char *what, long code) {
    printf("guest: draw: %-24s %s (%08lx)\n", what, SUCCEEDED(code) ? "ok" : "FAILED", code);
    fflush(stdout);
}
static double ms(void) {
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    return t.QuadPart * 1000.0 / f.QuadPart;
}
static const char shader[] =
    "cbuffer C : register(b0) { float4 tint; };\n"
    "struct V { float4 at : SV_Position; float4 color : COLOR; };\n"
    "V vs(float2 p : POSITION, float4 c : COLOR) { V v; v.at = float4(p, 0, 1); v.color = c; return v; }\n"
    "float4 ps(V v) : SV_Target { return v.color * tint; }\n";
struct vertex { float x, y, r, g, b, a; };

int main(void) {
    enum { W = 640, H = 360, FRAMES = 300, QUADS = 500 };
    WNDCLASSA c = {.lpfnWndProc = DefWindowProcA, .hInstance = GetModuleHandleA(NULL), .lpszClassName = "draw"};
    RegisterClassA(&c);
    HWND w = CreateWindowA("draw", "draw", WS_POPUP | WS_VISIBLE, 0, 0, W, H, NULL, NULL, c.hInstance, NULL);
    say("window", w ? 0 : E_FAIL);
    DXGI_SWAP_CHAIN_DESC d = {.BufferDesc = {.Width = W, .Height = H, .Format = DXGI_FORMAT_R8G8B8A8_UNORM}, .SampleDesc = {1, 0},
                              .BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT, .BufferCount = 2, .OutputWindow = w, .Windowed = TRUE};
    ID3D11Device *dev = NULL;
    ID3D11DeviceContext *x = NULL;
    IDXGISwapChain *chain = NULL;
    D3D_FEATURE_LEVEL level = 0;
    HRESULT r = D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0, NULL, 0, D3D11_SDK_VERSION, &d, &chain, &dev, &level, &x);
    say("device", r);
    if (FAILED(r)) return 1;
    ID3D11Texture2D *back = NULL, *copy = NULL;
    ID3D11RenderTargetView *target = NULL;
    say("back buffer", IDXGISwapChain_GetBuffer(chain, 0, &IID_ID3D11Texture2D, (void **)&back));
    say("target", ID3D11Device_CreateRenderTargetView(dev, (ID3D11Resource *)back, NULL, &target));
    ID3DBlob *vb = NULL, *pb = NULL, *e = NULL;
    say("compile vertex shader", D3DCompile(shader, sizeof shader - 1, NULL, NULL, NULL, "vs", "vs_4_0", 0, 0, &vb, &e));
    say("compile pixel shader", D3DCompile(shader, sizeof shader - 1, NULL, NULL, NULL, "ps", "ps_4_0", 0, 0, &pb, &e));
    if (!vb || !pb) return 1;
    ID3D11VertexShader *vs = NULL;
    ID3D11PixelShader *ps = NULL;
    ID3D11InputLayout *layout = NULL;
    ID3D11Device_CreateVertexShader(dev, ID3D10Blob_GetBufferPointer(vb), ID3D10Blob_GetBufferSize(vb), NULL, &vs);
    ID3D11Device_CreatePixelShader(dev, ID3D10Blob_GetBufferPointer(pb), ID3D10Blob_GetBufferSize(pb), NULL, &ps);
    D3D11_INPUT_ELEMENT_DESC in[] = {{"POSITION", 0, DXGI_FORMAT_R32G32_FLOAT, 0, 0, D3D11_INPUT_PER_VERTEX_DATA, 0},
                                     {"COLOR", 0, DXGI_FORMAT_R32G32B32A32_FLOAT, 0, 8, D3D11_INPUT_PER_VERTEX_DATA, 0}};
    say("layout", ID3D11Device_CreateInputLayout(dev, in, 2, ID3D10Blob_GetBufferPointer(vb), ID3D10Blob_GetBufferSize(vb), &layout));
    D3D11_BUFFER_DESC bd = {.ByteWidth = QUADS * 6 * sizeof(struct vertex), .Usage = D3D11_USAGE_DYNAMIC, .BindFlags = D3D11_BIND_VERTEX_BUFFER, .CPUAccessFlags = D3D11_CPU_ACCESS_WRITE};
    ID3D11Buffer *vertices = NULL, *constants = NULL;
    say("vertex buffer", ID3D11Device_CreateBuffer(dev, &bd, NULL, &vertices));
    bd.ByteWidth = 16;
    bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    say("constant buffer", ID3D11Device_CreateBuffer(dev, &bd, NULL, &constants));
    D3D11_TEXTURE2D_DESC td;
    ID3D11Texture2D_GetDesc(back, &td);
    td.Usage = D3D11_USAGE_STAGING;
    td.BindFlags = 0;
    td.MiscFlags = 0;
    td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    say("staging texture", ID3D11Device_CreateTexture2D(dev, &td, NULL, &copy));

    int wrong = 0, checked = 0;
    double from = ms(), longest = 0;
    for (int f = 0; f < FRAMES; f++) {
        double began = ms();
        MSG m;
        while (PeekMessageA(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageA(&m);
        const float tint[4] = {1, (f % 5) / 4.0f, 1, 1};
        D3D11_MAPPED_SUBRESOURCE map;
        if (FAILED(ID3D11DeviceContext_Map(x, (ID3D11Resource *)constants, 0, D3D11_MAP_WRITE_DISCARD, 0, &map))) { wrong++; break; }
        memcpy(map.pData, tint, sizeof tint);
        ID3D11DeviceContext_Unmap(x, (ID3D11Resource *)constants, 0);
        if (FAILED(ID3D11DeviceContext_Map(x, (ID3D11Resource *)vertices, 0, D3D11_MAP_WRITE_DISCARD, 0, &map))) { wrong++; break; }
        struct vertex *v = map.pData;
        for (int q = 0; q < QUADS; q++) { // 25 columns, 20 rows that cover all; the red of each changes
            float x0 = -1 + (q % 25) * 0.08f, y0 = -1 + (q / 25) * 0.1f, red = ((q + f) % 8) / 7.0f;
            const float px[6] = {0, 0, 0.08f, 0.08f, 0, 0.08f}, py[6] = {0, 0.1f, 0, 0, 0.1f, 0.1f};
            for (int i = 0; i < 6; i++) *v++ = (struct vertex){x0 + px[i], y0 + py[i], red, 1, 0, 1};
        }
        ID3D11DeviceContext_Unmap(x, (ID3D11Resource *)vertices, 0);
        const float blue[4] = {0, 0, 1, 1};
        ID3D11DeviceContext_ClearRenderTargetView(x, target, blue);
        D3D11_VIEWPORT view = {0, 0, W, H, 0, 1};
        UINT stride = sizeof(struct vertex), offset = 0;
        ID3D11DeviceContext_OMSetRenderTargets(x, 1, &target, NULL);
        ID3D11DeviceContext_RSSetViewports(x, 1, &view);
        ID3D11DeviceContext_IASetInputLayout(x, layout);
        ID3D11DeviceContext_IASetPrimitiveTopology(x, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        ID3D11DeviceContext_IASetVertexBuffers(x, 0, 1, &vertices, &stride, &offset);
        ID3D11DeviceContext_VSSetShader(x, vs, NULL, 0);
        ID3D11DeviceContext_PSSetShader(x, ps, NULL, 0);
        ID3D11DeviceContext_PSSetConstantBuffers(x, 0, 1, &constants);
        ID3D11RasterizerState *all = NULL;
        D3D11_RASTERIZER_DESC rd = {.FillMode = D3D11_FILL_SOLID, .CullMode = D3D11_CULL_NONE, .DepthClipEnable = TRUE};
        ID3D11Device_CreateRasterizerState(dev, &rd, &all);
        ID3D11DeviceContext_RSSetState(x, all);
        ID3D11RasterizerState_Release(all);
        ID3D11DeviceContext_Draw(x, QUADS * 6, 0);
        if (f % 50 == 7) {
            ID3D11DeviceContext_CopyResource(x, (ID3D11Resource *)copy, (ID3D11Resource *)back);
            if (FAILED(r = ID3D11DeviceContext_Map(x, (ID3D11Resource *)copy, 0, D3D11_MAP_READ, 0, &map))) { say("read back", r); wrong++; break; }
            for (int q = 0; q < QUADS; q++) {
                int px = (int)(((q % 25) + 0.5) * W / 25), py = H - 1 - (int)(((q / 25) + 0.5) * H / 20);
                const unsigned char *p = (unsigned char *)map.pData + py * map.RowPitch + px * 4;
                int red = (int)(((q + f) % 8) / 7.0 * 255 + 0.5), green = (int)(tint[1] * 255 + 0.5);
                checked++;
                if (abs(p[0] - red) > 2 || abs(p[1] - green) > 2 || p[2] > 2)
                    if (!wrong++) printf("guest: draw: frame %d square %d is %d %d %d, not %d %d 0\n", f, q, p[0], p[1], p[2], red, green);
            }
            ID3D11DeviceContext_Unmap(x, (ID3D11Resource *)copy, 0);
        }
        if (FAILED(r = IDXGISwapChain_Present(chain, 0, 0))) { say("present", r); wrong++; break; }
        double took = ms() - began;
        if (f > 10 && took > longest) longest = took;
    }
    double all = ms() - from;
    printf("guest: draw: %d pixels compared, %d wrong; %.1f pictures a second, longest %.1f ms\n", checked, wrong, FRAMES * 1000 / all, longest);
    printf("guest: draw: %s\n", checked && !wrong ? "ok" : "FAILED");
    printf("guest: done\n");
    fflush(stdout);
    return wrong != 0;
}
