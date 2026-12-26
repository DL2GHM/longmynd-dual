/* GPL-3.0-or-later. Remux AOM AV1 from MPEG-TS to fragmented MP4. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libavcodec/avcodec.h>
#include <libavcodec/bsf.h>
#include <libavformat/avformat.h>
#include <libavutil/intreadwrite.h>
#include <libavutil/mem.h>

#define AV01 MKTAG('A', 'V', '0', '1')

/* Remove each TS OBU start code and emulation prevention byte. Some
 * transmitters send low-overhead OBUs directly under the same descriptor. */
static void unwrap(AVPacket *packet) {
    unsigned char *data = packet->data;
    int size = packet->size, read = 0, write = 0;
    if (size < 3 || AV_RB24(data) != 1)
        return;
    while (read < size) {
        if (read + 2 < size && data[read] == 0 && data[read + 1] == 0) {
            if (data[read + 2] == 1) {
                read += 3;
                continue;
            }
            if (data[read + 2] == 3) {
                data[write++] = 0;
                data[write++] = 0;
                read += 3;
                continue;
            }
        }
        data[write++] = data[read++];
    }
    av_shrink_packet(packet, write);
}

static int sequence_header(const AVPacket *packet, int *offset) {
    int pos = 0;
    while (pos < packet->size) {
        int start = pos;
        unsigned char header = packet->data[pos++];
        int type = (header >> 3) & 15;
        if ((header & 0x81) || !(header & 2))
            return 0;
        pos += (header & 4) != 0;
        uint64_t size = 0;
        int shift = 0;
        unsigned char byte;
        do {
            if (pos >= packet->size || shift > 28)
                return 0;
            byte = packet->data[pos++];
            size |= (uint64_t)(byte & 127) << shift;
            shift += 7;
        } while (byte & 128);
        if (size > (uint64_t)(packet->size - pos))
            return 0;
        pos += (int)size;
        if (type == 1 && size > 0) {
            *offset = start;
            return pos - start;
        }
    }
    return 0;
}

static int write_packet(AVFormatContext *out, AVPacket *packet, const AVStream *source,
                        const AVStream *dest) {
    if (dest->codecpar->codec_type == AVMEDIA_TYPE_AUDIO)
        packet->flags |= AV_PKT_FLAG_KEY;
    av_packet_rescale_ts(packet, source->time_base, dest->time_base);
    packet->stream_index = dest->index;
    packet->pos = -1;
    return av_interleaved_write_frame(out, packet);
}

/* Keep one AAC frame per MP4 sample even when the sender packs several
 * ADTS frames into one PES packet. No samples are converted or re-encoded. */
static int write_aac(AVFormatContext *out, AVBSFContext *filter, const AVPacket *pes,
                     const AVStream *source, const AVStream *dest, AVPacket *frame) {
    static const int rates[] = {96000, 88200, 64000, 48000, 44100, 32000, 24000,
                                22050, 16000, 12000, 11025, 8000, 7350};
    int pos = 0, samples = 0, result = 0;
    while (pes->size - pos >= 7) {
        const unsigned char *data = pes->data + pos;
        int index = (data[2] >> 2) & 15;
        int length = ((data[3] & 3) << 11) | (data[4] << 3) | (data[5] >> 5);
        if (data[0] != 255 || (data[1] & 0xf6) != 0xf0 || index >= 13 ||
            length < 7 || length > pes->size - pos)
            break;
        result = av_packet_ref(frame, pes);
        if (result < 0)
            return result;
        frame->data += pos;
        frame->size = length;
        AVRational sample_time = {1, rates[index]};
        int64_t offset = av_rescale_q(samples, sample_time, source->time_base);
        samples += 1024 * ((data[6] & 3) + 1);
        frame->duration = av_rescale_q(samples, sample_time, source->time_base) - offset;
        if (frame->pts != AV_NOPTS_VALUE)
            frame->pts += offset;
        if (frame->dts != AV_NOPTS_VALUE)
            frame->dts += offset;
        else
            frame->dts = frame->pts;
        pos += length;
        result = av_bsf_send_packet(filter, frame);
        if (result >= 0)
            result = av_bsf_receive_packet(filter, frame);
        if (result >= 0)
            result = write_packet(out, frame, source, dest);
        av_packet_unref(frame);
        if (result < 0 && result != AVERROR(EAGAIN))
            return result;
    }
    return 0;
}

int main(int argc, char **argv) {
    int wanted_pid = argc == 2 ? atoi(argv[1]) : -1;
    if (argc > 2 || (argc == 2 && (wanted_pid < 1 || wanted_pid >= 8191)))
        return 2;
    AVFormatContext *in = NULL, *out = NULL;
    AVCodecParserContext *parser = NULL;
    AVCodecContext *codec = NULL;
    AVBSFContext *aac_filter = NULL;
    AVPacket *pkt = NULL, *frame = NULL;
    AVDictionary *options = NULL;
    AVStream *video = NULL, *audio = NULL, *out_video = NULL, *out_audio = NULL;
    int error = AVERROR(ENOMEM);
    int started = 0;

    av_log_set_level(AV_LOG_ERROR);
    av_dict_set(&options, "probesize", "1500000", 0);
    av_dict_set(&options, "max_probe_packets", "0", 0);
    av_dict_set(&options, "codec_whitelist", "aac,aac_fixed,mp3,mp3float,ac3,ac3_fixed", 0);
    av_dict_set(&options, "fflags", "+noparse+nofillin", 0);
    av_dict_set(&options, "analyzeduration", "1600000", 0);
    error = avformat_open_input(&in, "pipe:0", av_find_input_format("mpegts"), &options);
    av_dict_free(&options);
    if (error < 0)
        goto done;
    error = avformat_find_stream_info(in, NULL);
    if (error < 0)
        goto done;
    for (unsigned i = 0; i < in->nb_streams; i++) {
        AVStream *stream = in->streams[i];
        if (!video && (wanted_pid >= 0 ? stream->id == wanted_pid :
                       (stream->codecpar->codec_tag == AV01 || stream->codecpar->codec_id == AV_CODEC_ID_AV1)))
            video = stream;
    }
    if (!video) {
        error = AVERROR_STREAM_NOT_FOUND;
        goto done;
    }
    AVProgram *program = av_find_program_from_stream(in, NULL, video->index);
    for (unsigned i = 0; i < in->nb_streams; i++) {
        AVStream *stream = in->streams[i];
        enum AVCodecID id = stream->codecpar->codec_id;
        if ((id == AV_CODEC_ID_AAC || id == AV_CODEC_ID_MP3 || id == AV_CODEC_ID_AC3) &&
            (!program || av_find_program_from_stream(in, NULL, i) == program)) {
            audio = stream;
            break;
        }
    }
    error = avformat_alloc_output_context2(&out, NULL, "mp4", "pipe:1");
    if (error < 0)
        goto done;
    out->flags |= AVFMT_FLAG_FLUSH_PACKETS;
    out_video = avformat_new_stream(out, NULL);
    parser = av_parser_init(AV_CODEC_ID_AV1);
    codec = avcodec_alloc_context3(NULL);
    pkt = av_packet_alloc();
    frame = av_packet_alloc();
    if (!out_video || !parser || !codec || !pkt || !frame) {
        error = AVERROR(ENOMEM);
        goto done;
    }
    codec->codec_type = AVMEDIA_TYPE_VIDEO;
    codec->codec_id = AV_CODEC_ID_AV1;
    parser->flags |= PARSER_FLAG_COMPLETE_FRAMES;
    out_video->time_base = video->time_base;
    if (audio) {
        out_audio = avformat_new_stream(out, NULL);
        if (!out_audio) {
            error = AVERROR(ENOMEM);
            goto done;
        }
        error = avcodec_parameters_copy(out_audio->codecpar, audio->codecpar);
        if (error < 0)
            goto done;
        out_audio->codecpar->codec_tag = 0;
        out_audio->time_base = audio->time_base;
        if (audio->codecpar->codec_id == AV_CODEC_ID_AAC) {
            error = av_bsf_alloc(av_bsf_get_by_name("aac_adtstoasc"), &aac_filter);
            if (error < 0)
                goto done;
            error = avcodec_parameters_copy(aac_filter->par_in, audio->codecpar);
            if (error < 0)
                goto done;
            aac_filter->time_base_in = audio->time_base;
            if ((error = av_bsf_init(aac_filter)) < 0)
                goto done;
        }
    }
    while ((error = av_read_frame(in, pkt)) >= 0) {
        AVStream *source = in->streams[pkt->stream_index];
        AVStream *dest = NULL;
        if (pkt->flags & AV_PKT_FLAG_CORRUPT)
            goto skip;
        if (source == video) {
            uint8_t *parsed = NULL;
            int parsed_size = 0;
            error = av_packet_make_writable(pkt);
            if (error < 0)
                goto done;
            unwrap(pkt);
            int header_offset = 0;
            int header_size = started ? 0 : sequence_header(pkt, &header_offset);
            if (!started && !header_size)
                goto skip;
            av_parser_parse2(parser, codec, &parsed, &parsed_size, pkt->data, pkt->size,
                             pkt->pts, pkt->dts, pkt->pos);
            if (pkt->dts == AV_NOPTS_VALUE)
                pkt->dts = pkt->pts;
            if (pkt->pts == AV_NOPTS_VALUE)
                pkt->pts = pkt->dts;
            if (pkt->pts == AV_NOPTS_VALUE)
                goto skip;
            pkt->flags &= ~AV_PKT_FLAG_KEY;
            if (parser->key_frame == 1)
                pkt->flags |= AV_PKT_FLAG_KEY;
            if (!started) {
                if (parser->key_frame != 1 || parser->width <= 0 || parser->height <= 0)
                    goto skip;
                error = avcodec_parameters_from_context(out_video->codecpar, codec);
                if (error < 0)
                    goto done;
                out_video->codecpar->width = parser->width;
                out_video->codecpar->height = parser->height;
                out_video->codecpar->format = parser->format;
                out_video->codecpar->extradata = av_mallocz(header_size + AV_INPUT_BUFFER_PADDING_SIZE);
                if (!out_video->codecpar->extradata) {
                    error = AVERROR(ENOMEM);
                    goto done;
                }
                out_video->codecpar->extradata_size = header_size;
                memcpy(out_video->codecpar->extradata, pkt->data + header_offset, header_size);
                error = avio_open(&out->pb, "pipe:1", AVIO_FLAG_WRITE);
                if (error < 0)
                    goto done;
                av_dict_set(&options, "movflags", "frag_keyframe+delay_moov+default_base_moof+skip_trailer", 0);
                error = avformat_write_header(out, &options);
                av_dict_free(&options);
                if (error < 0)
                    goto done;
                started = 1;
            }
            dest = out_video;
        } else if (started && source == audio) {
            if (aac_filter) {
                error = write_aac(out, aac_filter, pkt, source, out_audio, frame);
                if (error < 0)
                    goto done;
                goto skip;
            }
            dest = out_audio;
        }
        if (dest) {
            error = write_packet(out, pkt, source, dest);
            if (error < 0)
                goto done;
        }
skip:
        av_packet_unref(pkt);
    }
    if (error == AVERROR_EOF && started)
        error = av_write_trailer(out);
done:
    if (error < 0) {
        char message[AV_ERROR_MAX_STRING_SIZE];
        av_strerror(error, message, sizeof(message));
        fprintf(stderr, "Longmynd AV1: %s\n", message);
    }
    av_dict_free(&options);
    av_packet_free(&pkt);
    av_packet_free(&frame);
    if (parser)
        av_parser_close(parser);
    avcodec_free_context(&codec);
    av_bsf_free(&aac_filter);
    if (out) {
        avio_closep(&out->pb);
        avformat_free_context(out);
    }
    avformat_close_input(&in);
    return error < 0;
}
