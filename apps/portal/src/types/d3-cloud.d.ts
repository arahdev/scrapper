declare module "d3-cloud" {
  export type CloudWord = {
    text?: string;
    size?: number;
    font?: string;
    style?: string;
    weight?: string | number;
    rotate?: number;
    padding?: number;
    x?: number;
    y?: number;
    width?: number;
    height?: number;
  };

  export type CloudBounds = [{ x: number; y: number }, { x: number; y: number }] | null;
  export type CloudSpiral = "archimedean" | "rectangular" | ((size: [number, number]) => (t: number) => [number, number]);

  export type CloudLayout<TWord extends CloudWord> = {
    start(): CloudLayout<TWord>;
    stop(): CloudLayout<TWord>;
    size(): [number, number];
    size(size: [number, number]): CloudLayout<TWord>;
    words(): TWord[];
    words(words: TWord[]): CloudLayout<TWord>;
    padding(padding: number | ((word: TWord, index: number) => number)): CloudLayout<TWord>;
    rotate(rotate: number | ((word: TWord, index: number) => number)): CloudLayout<TWord>;
    font(font: string | ((word: TWord, index: number) => string)): CloudLayout<TWord>;
    fontSize(fontSize: number | ((word: TWord, index: number) => number)): CloudLayout<TWord>;
    spiral(spiral: CloudSpiral): CloudLayout<TWord>;
    random(random: () => number): CloudLayout<TWord>;
    on(type: "word", listener: (word: TWord) => void): CloudLayout<TWord>;
    on(type: "end", listener: (words: TWord[], bounds: CloudBounds) => void): CloudLayout<TWord>;
  };

  export default function cloud<TWord extends CloudWord = CloudWord>(): CloudLayout<TWord>;
}
