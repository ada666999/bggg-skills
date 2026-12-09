// Local macOS Vision OCR. Coordinates use the upright source image's top-left corner.
#import <Vision/Vision.h>
#import <ImageIO/ImageIO.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 2) { fprintf(stderr, "Usage: recognize_text IMAGE\n"); return 2; }
        NSURL *url = [NSURL fileURLWithPath:@(argv[1])];
        CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)url, NULL);
        CGImageRef image = source ? CGImageSourceCreateImageAtIndex(source, 0, NULL) : NULL;
        if (!image) { fprintf(stderr, "Cannot read image\n"); return 1; }
        size_t w = CGImageGetWidth(image), h = CGImageGetHeight(image);
        VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
        request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
        request.recognitionLanguages = @[@"zh-Hans", @"en-US"];
        VNImageRequestHandler *handler = [[VNImageRequestHandler alloc] initWithCGImage:image options:@{}];
        NSError *error = nil;
        if (![handler performRequests:@[request] error:&error]) {
            fprintf(stderr, "%s\n", error.localizedDescription.UTF8String); return 1;
        }
        NSMutableArray *rows = [NSMutableArray array];
        for (VNRecognizedTextObservation *obs in request.results) {
            VNRecognizedText *match = [obs topCandidates:1].firstObject;
            if (!match) continue;
            CGRect b = obs.boundingBox;
            [rows addObject:@{@"text":match.string, @"confidence":@(match.confidence),
                @"x":@(lround(b.origin.x*w)), @"y":@(lround((1-CGRectGetMaxY(b))*h)),
                @"width":@(lround(b.size.width*w)), @"height":@(lround(b.size.height*h))}];
        }
        NSData *json = [NSJSONSerialization dataWithJSONObject:rows options:NSJSONWritingPrettyPrinted error:&error];
        if (!json) return 1;
        fwrite(json.bytes, 1, json.length, stdout);
        CGImageRelease(image);
        CFRelease(source);
        return 0;
    }
}
