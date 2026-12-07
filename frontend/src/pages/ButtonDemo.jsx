import { LiquidButton, MetalButton, Button } from "@/components/ui/liquid-glass-button";

export default function ButtonDemo() {
  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-purple-900 to-slate-900 p-8">
      <div className="max-w-4xl mx-auto space-y-12">
        <div className="text-center space-y-4">
          <h1 className="text-4xl font-bold text-white">Button Components Demo</h1>
          <p className="text-slate-300">Liquid Glass, Metal, and Standard Buttons</p>
        </div>

        {/* Liquid Glass Button */}
        <div className="space-y-6">
          <h2 className="text-2xl font-semibold text-white border-b border-slate-700 pb-2">
            Liquid Glass Button
          </h2>
          <div className="flex flex-wrap gap-4 justify-center">
            <LiquidButton>
              Liquid Glass
            </LiquidButton>
            <LiquidButton variant="outline">
              Outline Variant
            </LiquidButton>
            <LiquidButton variant="secondary">
              Secondary Variant
            </LiquidButton>
            <LiquidButton variant="ghost">
              Ghost Variant
            </LiquidButton>
          </div>
        </div>

        {/* Metal Button */}
        <div className="space-y-6">
          <h2 className="text-2xl font-semibold text-white border-b border-slate-700 pb-2">
            Metal Button
          </h2>
          <div className="flex flex-wrap gap-4 justify-center">
            <MetalButton variant="default">
              Default Metal
            </MetalButton>
            <MetalButton variant="primary">
              Primary Metal
            </MetalButton>
            <MetalButton variant="success">
              Success Metal
            </MetalButton>
            <MetalButton variant="error">
              Error Metal
            </MetalButton>
            <MetalButton variant="gold">
              Gold Metal
            </MetalButton>
            <MetalButton variant="bronze">
              Bronze Metal
            </MetalButton>
          </div>
        </div>

        {/* Standard Button */}
        <div className="space-y-6">
          <h2 className="text-2xl font-semibold text-white border-b border-slate-700 pb-2">
            Standard Button
          </h2>
          <div className="flex flex-wrap gap-4 justify-center">
            <Button>Default</Button>
            <Button variant="destructive">Destructive</Button>
            <Button variant="outline">Outline</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="link">Link</Button>
          </div>
        </div>

        {/* Sizes */}
        <div className="space-y-6">
          <h2 className="text-2xl font-semibold text-white border-b border-slate-700 pb-2">
            Size Variants
          </h2>
          <div className="flex flex-wrap gap-4 justify-center items-center">
            <LiquidButton size="sm">Small</LiquidButton>
            <LiquidButton size="default">Default</LiquidButton>
            <LiquidButton size="lg">Large</LiquidButton>
            <LiquidButton size="xl">XL</LiquidButton>
            <LiquidButton size="xxl">XXL</LiquidButton>
          </div>
        </div>
      </div>
    </div>
  );
}
